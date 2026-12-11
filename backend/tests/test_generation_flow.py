import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from io import BytesIO
from uuid import uuid4

import httpx

TEST_ROOT = tempfile.mkdtemp(prefix="atoms-demo-tests-")
os.environ["DATABASE_PATH"] = os.path.join(TEST_ROOT, "test.sqlite")
PROFILE_PREFIXES = (
    "LLM_PROFILE_GPT_62_SOL",
    "LLM_PROFILE_CLAUDE_SONNET_55",
    "LLM_PROFILE_GEMINI_4_NEON",
    "LLM_PROFILE_QWEN_38_FLASH",
    "LLM_PROFILE_DEEPSEEK_V41_FLASH",
)
for prefix in PROFILE_PREFIXES:
    for suffix in ("BASE_URL", "API_KEY", "MODEL"):
        os.environ[prefix + "_" + suffix] = ""

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.db.session import SessionLocal
from app.models.project import Activity, Project, Task, Version
from app.schemas.generation import AppSpec, GeneratedOutput
from app.services.llm import (
    LLMConfigurationError,
    LLMProviderError,
    complete_generation,
    complete_text,
    is_llm_configured,
)
from app.main import recover_interrupted_tasks

AGENT_MODELS = {
    "mike": "gpt_62_sol",
    "emma": "gpt_62_sol",
    "bob": "gpt_62_sol",
    "alex": "gpt_62_sol",
}
LOCAL_PROFILE = {
    "LLM_PROFILE_GPT_62_SOL_BASE_URL": "http://127.0.0.1:11434/v1",
    "LLM_PROFILE_GPT_62_SOL_API_KEY": "",
    "LLM_PROFILE_GPT_62_SOL_MODEL": "qwen2.5:7b",
}
LOCAL_QWEN_PROFILE = {
    "LLM_PROFILE_QWEN_38_FLASH_BASE_URL": "http://127.0.0.1:11434/v1",
    "LLM_PROFILE_QWEN_38_FLASH_API_KEY": "",
    "LLM_PROFILE_QWEN_38_FLASH_MODEL": "qwen2.5:7b",
}
DEEPSEEK_PROFILE = {
    "LLM_PROFILE_DEEPSEEK_V41_FLASH_BASE_URL": "https://api.deepseek.com",
    "LLM_PROFILE_DEEPSEEK_V41_FLASH_API_KEY": "test-key",
    "LLM_PROFILE_DEEPSEEK_V41_FLASH_MODEL": "deepseek-flash",
}


def build_output(
    prompt,
    project_type,
    brief,
    product_scope,
    architecture,
    current_spec=None,
    profile_id="gpt_62_sol",
):
    spec = AppSpec.parse_obj(
        {
            "title": "宠物预约工作台",
            "description": "查看和管理宠物美容预约",
            "navigation": ["总览", "预约"],
            "theme": {"primary_color": "#7567e8"},
            "sections": [
                {
                    "kind": "hero",
                    "title": "预约总览",
                    "description": "查看今日安排",
                },
                {
                    "kind": "metrics",
                    "title": "关键指标",
                    "items": [
                        {
                            "title": "预约",
                            "label": "今日预约",
                            "value": "12",
                            "description": "较昨日增加",
                        }
                    ],
                },
                {
                    "kind": "table",
                    "title": "预约列表",
                    "columns": ["宠物", "时间"],
                    "rows": [["小狗", "10:00"]],
                },
                {
                    "kind": "form",
                    "title": "新增预约",
                    "fields": [
                        {"name": "owner", "label": "主人姓名", "field_type": "text"}
                    ],
                },
            ],
        }
    )
    return GeneratedOutput(
        summary="根据需求生成宠物预约管理工作台。",
        app_spec=spec,
        vue_source=(
            "<script setup>const generated = true</script>\n"
            "<template><main>Generated pet booking app</main></template>"
        ),
    )


class GenerationFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)
        shutil.rmtree(TEST_ROOT, ignore_errors=True)

    def create_project(self):
        response = self.client.post(
            "/api/v1/projects",
            json={
                "project_type": "saas",
                "prompt": "Build a pet grooming appointment dashboard with bookings",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def test_admin_auth_protects_workspace_but_keeps_published_reads_public(self):
        auth_config = {
            "ADMIN_AUTH_REQUIRED": "true",
            "ADMIN_PASSWORD": "test-admin-password-that-is-long-enough",
            "ADMIN_SESSION_SECRET": "test-session-secret-that-is-long-enough",
            "APP_ENV": "test",
        }
        with patch.dict(os.environ, auth_config):
            self.assertEqual(
                self.client.get("/api/v1/projects").status_code,
                401,
            )
            self.assertEqual(
                self.client.get("/api/v1/health").status_code,
                200,
            )
            self.assertEqual(
                self.client.get("/api/v1/public/projects/not-published").status_code,
                404,
            )
            bad_login = self.client.post(
                "/api/v1/auth/login",
                json={"password": "wrong-password"},
            )
            self.assertEqual(bad_login.status_code, 401)
            login = self.client.post(
                "/api/v1/auth/login",
                json={"password": auth_config["ADMIN_PASSWORD"]},
            )
            self.assertEqual(login.status_code, 200, login.text)
            self.assertEqual(
                self.client.get("/api/v1/projects").status_code,
                200,
            )

    def test_preview_state_is_persisted_by_project_version(self):
        project_id = self.create_project()
        db = SessionLocal()
        try:
            project = db.query(Project).filter(Project.id == project_id).first()
            version = Version(
                id=str(uuid4()),
                project_id=project_id,
                version_number=1,
                summary="待办事项版本",
                app_spec=build_output(
                    "待办事项",
                    "other",
                    "待办事项",
                    "新增、勾选、删除",
                    "安全预览",
                ).app_spec.dict(),
            )
            project.preview_config = {"theme": {"primary_color": "#7567e8"}}
            db.add(version)
            db.commit()
            version_id = version.id
        finally:
            db.close()

        initial = self.client.get(
            "/api/v1/projects/{}/preview-state".format(project_id),
            params={"version_id": version_id},
        )
        self.assertEqual(initial.status_code, 200)
        self.assertEqual(initial.json()["todo_items"], [])

        updated = self.client.put(
            "/api/v1/projects/{}/preview-state".format(project_id),
            params={"version_id": version_id},
            json={
                "todo_items": [
                    {"id": "todo-1", "text": "本地持久化任务", "completed": True}
                ]
            },
        )
        self.assertEqual(updated.status_code, 200)

        restored = self.client.get(
            "/api/v1/projects/{}/preview-state".format(project_id),
            params={"version_id": version_id},
        )
        self.assertEqual(
            restored.json()["todo_items"],
            [{"id": "todo-1", "text": "本地持久化任务", "completed": True}],
        )

    def test_unconfigured_models_are_hidden_and_build_is_rejected(self):
        project_id = self.create_project()
        self.assertEqual(self.client.get("/api/v1/models").json(), [])
        response = self.client.post(
            "/api/v1/projects/{}/build".format(project_id),
            json={"agent_models": AGENT_MODELS},
        )
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["detail"]["code"], "NO_MODELS_CONFIGURED")
        self.assertFalse(self.client.get("/api/v1/health").json()["llm_configured"])
        self.assertEqual(self.client.get("/api/v1/projects/{}/tasks".format(project_id)).json(), [])

    def test_local_ollama_configuration_works_without_api_key(self):
        response = httpx.Response(
            200,
            json={"choices": [{"message": {"content": "local model response"}}]},
        )
        with patch.dict(os.environ, LOCAL_PROFILE), patch(
            "app.services.llm.httpx.post", return_value=response
        ) as post:
            self.assertTrue(is_llm_configured())
            self.assertTrue(self.client.get("/api/v1/health").json()["llm_configured"])
            models = self.client.get("/api/v1/models").json()
            self.assertEqual([model["id"] for model in models], ["gpt_62_sol"])
            self.assertNotIn("api_key", models[0])
            self.assertEqual(
                complete_text("system", "user", "gpt_62_sol"),
                "local model response",
            )
            self.assertNotIn("Authorization", post.call_args.kwargs["headers"])
            self.assertEqual(
                post.call_args.args[0],
                "http://127.0.0.1:11434/v1/chat/completions",
            )

    def test_remote_provider_still_requires_api_key(self):
        with patch.dict(
            os.environ,
            {
                "LLM_PROFILE_GPT_62_SOL_BASE_URL": "https://api.example.com/v1",
                "LLM_PROFILE_GPT_62_SOL_API_KEY": "",
                "LLM_PROFILE_GPT_62_SOL_MODEL": "demo-model",
            },
        ):
            self.assertFalse(is_llm_configured())
            with self.assertRaises(LLMConfigurationError):
                complete_text("system", "user", "gpt_62_sol")

    def test_deepseek_generation_disables_thinking_mode(self):
        response = httpx.Response(
            200,
            json={"choices": [{"message": {"content": "response"}}]},
        )
        with patch.dict(os.environ, DEEPSEEK_PROFILE), patch(
            "app.services.llm.httpx.post", return_value=response
        ) as post:
            self.assertEqual(
                complete_text("system", "user", "deepseek_v41_flash"),
                "response",
            )
        self.assertEqual(
            post.call_args.kwargs["json"]["thinking"],
            {"type": "disabled"},
        )

    def test_deepseek_app_generation_requests_json_object(self):
        output = build_output(
            "prompt",
            "website",
            "brief",
            "scope",
            "architecture",
        )
        with patch(
            "app.services.llm._completion",
            return_value=output.json(),
        ) as completion:
            result = complete_generation(
                "prompt",
                "website",
                "brief",
                "scope",
                "architecture",
                profile_id="deepseek_v41_flash",
            )
        self.assertEqual(result.summary, output.summary)
        self.assertEqual(
            completion.call_args.kwargs["response_format"],
            {"type": "json_object"},
        )

    def test_deepseek_app_generation_retries_invalid_json_once(self):
        output = build_output(
            "prompt",
            "website",
            "brief",
            "scope",
            "architecture",
        )
        with patch(
            "app.services.llm._completion",
            side_effect=["not json", output.json()],
        ) as completion:
            result = complete_generation(
                "prompt",
                "website",
                "brief",
                "scope",
                "architecture",
                profile_id="deepseek_v41_flash",
            )
        self.assertEqual(result.summary, output.summary)
        self.assertEqual(completion.call_count, 2)
        self.assertEqual(completion.call_args.kwargs["max_tokens"], 12000)

    def test_agent_model_selection_is_persisted_and_routed_per_agent(self):
        project_id = self.create_project()
        settings = dict(LOCAL_PROFILE)
        settings.update(LOCAL_QWEN_PROFILE)
        selected_models = {
            "mike": "gpt_62_sol",
            "emma": "qwen_38_flash",
            "bob": "gpt_62_sol",
            "alex": "qwen_38_flash",
        }
        routed_models = []

        def capture_text(system_prompt, user_prompt, profile_id):
            routed_models.append(profile_id)
            return "测试阶段摘要。"

        def capture_generation(
            prompt,
            project_type,
            brief,
            product_scope,
            architecture,
            current_spec=None,
            profile_id="gpt_62_sol",
        ):
            routed_models.append(profile_id)
            return build_output(
                prompt,
                project_type,
                brief,
                product_scope,
                architecture,
                current_spec,
                profile_id,
            )

        with patch.dict(os.environ, settings), patch(
            "app.services.workflow.complete_text",
            side_effect=capture_text,
        ), patch(
            "app.services.workflow.complete_generation",
            side_effect=capture_generation,
        ):
            response = self.client.post(
                "/api/v1/projects/{}/build".format(project_id),
                json={"agent_models": selected_models},
            )

        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()["agent_models"], selected_models)
        self.assertEqual(
            routed_models,
            ["gpt_62_sol", "qwen_38_flash", "gpt_62_sol", "qwen_38_flash"],
        )

    def test_unavailable_model_profile_is_rejected(self):
        project_id = self.create_project()
        selected_models = dict(AGENT_MODELS)
        selected_models["mike"] = "not_configured"
        with patch.dict(os.environ, LOCAL_PROFILE):
            response = self.client.post(
                "/api/v1/projects/{}/build".format(project_id),
                json={"agent_models": selected_models},
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(
            response.json()["detail"]["code"],
            "MODEL_PROFILE_UNAVAILABLE",
        )

    def test_invalid_model_output_does_not_create_a_successful_version(self):
        project_id = self.create_project()
        with patch.dict(os.environ, LOCAL_PROFILE), patch(
            "app.services.workflow.complete_text",
            return_value="测试阶段摘要。",
        ), patch(
            "app.services.workflow.complete_generation",
            side_effect=LLMProviderError("模型生成结果未通过应用规格校验，任务未完成。"),
        ):
            queued = self.client.post(
                "/api/v1/projects/{}/build".format(project_id),
                json={"agent_models": AGENT_MODELS},
            )
            task = self.client.get(
                "/api/v1/tasks/{}".format(queued.json()["id"])
            ).json()
        self.assertEqual(task["status"], "failed")
        self.assertIn("规格校验", task["error_message"])
        self.assertEqual(
            self.client.get(
                "/api/v1/projects/{}/versions".format(project_id)
            ).json(),
            [],
        )

    def test_failed_task_retry_reuses_prompt_without_duplicate_user_message(self):
        project_id = self.create_project()
        with patch.dict(os.environ, LOCAL_PROFILE), patch(
            "app.services.workflow.complete_text",
            side_effect=LLMProviderError("测试用模型错误"),
        ):
            failed_response = self.client.post(
                "/api/v1/projects/{}/build".format(project_id),
                json={"agent_models": AGENT_MODELS},
            )
        self.assertEqual(failed_response.status_code, 202, failed_response.text)
        failed = failed_response.json()
        self.assertEqual(
            self.client.get("/api/v1/tasks/{}".format(failed["id"])).json()["status"],
            "failed",
        )
        with patch.dict(os.environ, LOCAL_PROFILE), patch(
            "app.services.workflow.complete_text",
            return_value="测试阶段摘要。",
        ), patch(
            "app.services.workflow.complete_generation",
            side_effect=build_output,
        ):
            retried = self.client.post(
                "/api/v1/tasks/{}/retry".format(failed["id"]),
                json={"agent_models": AGENT_MODELS},
            )
        self.assertEqual(retried.status_code, 202, retried.text)
        task = self.client.get(
            "/api/v1/tasks/{}".format(retried.json()["id"])
        ).json()
        self.assertEqual(task["status"], "completed")
        self.assertEqual(
            task["prompt"],
            "Build a pet grooming appointment dashboard with bookings",
        )
        project = self.client.get("/api/v1/projects/{}".format(project_id)).json()
        user_messages = [item for item in project["messages"] if item["role"] == "user"]
        self.assertEqual(len(user_messages), 1)

    def test_app_spec_rejects_mismatched_table_data(self):
        with self.assertRaises(ValidationError):
            AppSpec.parse_obj(
                {
                    "title": "Invalid table",
                    "description": "invalid",
                    "navigation": ["Home"],
                    "sections": [
                        {
                            "kind": "table",
                            "title": "Records",
                            "columns": ["Name", "Status"],
                            "rows": [["Only one cell"]],
                        }
                    ],
                }
            )

    def test_interrupted_tasks_are_recovered_after_restart(self):
        project_id = self.create_project()
        db = SessionLocal()
        try:
            project = db.query(Project).filter(Project.id == project_id).first()
            project.status = "building"
            task = Task(
                id=str(uuid4()),
                project_id=project_id,
                prompt="Initial build prompt",
                status="running",
            )
            task.model_assignments = []
            task.activities = [
                Activity(
                    id=str(uuid4()),
                    task_id=task.id,
                    agent_key="mike",
                    title="分析需求",
                    detail="正在分析",
                    status="running",
                    sequence=1,
                )
            ]
            db.add(task)
            db.commit()
            task_id = task.id
        finally:
            db.close()

        recover_interrupted_tasks()
        recovered = self.client.get("/api/v1/tasks/{}".format(task_id)).json()
        self.assertEqual(recovered["status"], "failed")
        self.assertIn("服务在构建完成前重启", recovered["error_message"])
        self.assertEqual(recovered["activities"][0]["status"], "failed")

    def test_generation_iteration_publish_and_export(self):
        project_id = self.create_project()
        with patch.dict(os.environ, LOCAL_PROFILE), patch(
            "app.services.workflow.complete_text",
            return_value="测试模型生成的需求分析和产品方案。",
        ), patch(
            "app.services.workflow.complete_generation",
            side_effect=build_output,
        ):
            queued = self.client.post(
                "/api/v1/projects/{}/build".format(project_id),
                json={"agent_models": AGENT_MODELS},
            )
            self.assertEqual(queued.status_code, 202, queued.text)
            task = self.client.get(
                "/api/v1/tasks/{}".format(queued.json()["id"])
            ).json()
            self.assertEqual(task["status"], "completed")
            self.assertEqual(task["agent_models"], AGENT_MODELS)
            self.assertTrue(
                all(activity["status"] == "completed" for activity in task["activities"])
            )

            versions = self.client.get(
                "/api/v1/projects/{}/versions".format(project_id)
            ).json()
            self.assertEqual([version["version_number"] for version in versions], [1])
            files = self.client.get(
                "/api/v1/projects/{}/files".format(project_id)
            ).json()
            self.assertEqual(files[0]["path"], "src/App.vue")

            published = self.client.post(
                "/api/v1/projects/{}/publish".format(project_id)
            )
            self.assertEqual(published.status_code, 200)
            self.assertEqual(published.json()["url"], "/p/" + project_id)
            self.assertEqual(
                self.client.get(
                    "/api/v1/public/projects/{}".format(project_id)
                ).json()["version_number"],
                1,
            )

            export = self.client.get(
                "/api/v1/projects/{}/export".format(project_id)
            )
            self.assertEqual(export.status_code, 200)
            with ZipFile(BytesIO(export.content)) as archive:
                self.assertEqual(
                    set(archive.namelist()),
                    {"app-spec.json", "src/App.vue"},
                )

            changed = self.client.post(
                "/api/v1/projects/{}/messages".format(project_id),
                json={
                    "content": "Add customer notes to the booking screen",
                    "agent_models": AGENT_MODELS,
                },
            )
            self.assertEqual(changed.status_code, 202, changed.text)
            updated_task = self.client.get(
                "/api/v1/tasks/{}".format(changed.json()["id"])
            ).json()
            self.assertEqual(updated_task["status"], "completed")
            versions = self.client.get(
                "/api/v1/projects/{}/versions".format(project_id)
            ).json()
            self.assertEqual(
                [version["version_number"] for version in versions], [2, 1]
            )
            public_app = self.client.get(
                "/api/v1/public/projects/{}".format(project_id)
            ).json()
            self.assertEqual(public_app["version_number"], 1)


if __name__ == "__main__":
    unittest.main()
