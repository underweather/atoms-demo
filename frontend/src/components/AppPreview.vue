<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NButton, NInput, NSelect } from 'naive-ui'
import type { AppSpec } from '../types/project'

const props = defineProps<{ spec: AppSpec }>()
const activeNavigation = ref(0)
const activeTabs = ref<Record<number, number>>({})
const tableFilters = ref<Record<number, string>>({})
const formValues = ref<Record<number, Record<string, string>>>({})
const formFeedback = ref<Record<number, string>>({})
const formErrors = ref<Record<number, string>>({})

watch(
  () => props.spec,
  (spec) => {
    formValues.value = Object.fromEntries(
      spec.sections.map((section, index) => [
        index,
        Object.fromEntries(section.fields.map((field) => [field.name, ''])),
      ]),
    )
    activeTabs.value = {}
    tableFilters.value = {}
    formFeedback.value = {}
    formErrors.value = {}
  },
  { immediate: true, deep: true },
)

const themeStyle = computed(() => ({
  '--preview-accent': props.spec.theme.primary_color,
}))

function chooseNavigation(index: number): void {
  activeNavigation.value = index
  const section = props.spec.sections[Math.min(index, props.spec.sections.length - 1)]
  if (section) {
    document.getElementById(`preview-section-${props.spec.sections.indexOf(section)}`)?.scrollIntoView({
      behavior: 'smooth',
      block: 'start',
    })
  }
}

function visibleRows(index: number): string[][] {
  const section = props.spec.sections[index]
  const filter = (tableFilters.value[index] ?? '').trim().toLocaleLowerCase()
  return filter
    ? section.rows.filter((row) => row.join(' ').toLocaleLowerCase().includes(filter))
    : section.rows
}

function submitForm(index: number): void {
  const section = props.spec.sections[index]
  const values = formValues.value[index] ?? {}
  const missing = section.fields.find((field) => !values[field.name]?.trim())
  if (missing) {
    formErrors.value[index] = `请填写${missing.label}`
    formFeedback.value[index] = ''
    return
  }
  const invalidEmail = section.fields.find(
    (field) =>
      field.field_type === 'email' &&
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values[field.name] ?? ''),
  )
  if (invalidEmail) {
    formErrors.value[index] = `请检查${invalidEmail.label}格式`
    formFeedback.value[index] = ''
    return
  }
  formErrors.value[index] = ''
  formFeedback.value[index] = '已完成演示提交，数据不会发送到外部服务。'
}
</script>

<template>
  <div class="generated-app" :style="themeStyle">
    <header class="generated-header">
      <a class="generated-brand" href="#" @click.prevent="chooseNavigation(0)">
        <span class="generated-mark">✳</span>
        <span>{{ spec.title }}</span>
      </a>
      <nav class="generated-nav" aria-label="应用导航">
        <button
          v-for="(item, index) in spec.navigation"
          :key="`${item}-${index}`"
          type="button"
          :class="{ active: activeNavigation === index }"
          @click="chooseNavigation(index)"
        >
          {{ item }}
        </button>
      </nav>
    </header>

    <main class="generated-content">
      <section
        v-for="(section, index) in spec.sections"
        :id="`preview-section-${index}`"
        :key="`${section.kind}-${index}`"
        class="generated-section"
        :class="`section-${section.kind}`"
      >
        <template v-if="section.kind === 'hero'">
          <div class="generated-hero">
            <div class="generated-eyebrow">WORKSPACE</div>
            <h1>{{ section.title }}</h1>
            <p v-if="section.description">{{ section.description }}</p>
            <NButton type="primary" @click="chooseNavigation(1)">开始使用</NButton>
          </div>
        </template>

        <template v-else-if="section.kind === 'metrics'">
          <div class="generated-section-heading">
            <div>
              <h2>{{ section.title }}</h2>
              <p v-if="section.description">{{ section.description }}</p>
            </div>
          </div>
          <div class="generated-metrics">
            <article v-for="(item, itemIndex) in section.items" :key="itemIndex">
              <span>{{ item.label || item.title }}</span>
              <strong>{{ item.value || '—' }}</strong>
              <small v-if="item.description">{{ item.description }}</small>
            </article>
          </div>
        </template>

        <template v-else-if="section.kind === 'cards'">
          <div class="generated-section-heading">
            <div>
              <h2>{{ section.title }}</h2>
              <p v-if="section.description">{{ section.description }}</p>
            </div>
          </div>
          <div class="generated-cards">
            <article v-for="(item, itemIndex) in section.items" :key="itemIndex">
              <span class="generated-card-icon">{{ itemIndex + 1 }}</span>
              <h3>{{ item.title }}</h3>
              <p v-if="item.description">{{ item.description }}</p>
              <strong v-if="item.value">{{ item.value }}</strong>
            </article>
          </div>
        </template>

        <template v-else-if="section.kind === 'table'">
          <div class="generated-section-heading">
            <div>
              <h2>{{ section.title }}</h2>
              <p v-if="section.description">{{ section.description }}</p>
            </div>
            <NInput
              v-model:value="tableFilters[index]"
              class="generated-filter"
              clearable
              placeholder="筛选内容"
              aria-label="筛选表格内容"
            />
          </div>
          <div class="generated-table-wrap">
            <table class="generated-table">
              <thead>
                <tr>
                  <th v-for="(column, columnIndex) in section.columns" :key="columnIndex">
                    {{ column }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, rowIndex) in visibleRows(index)" :key="rowIndex">
                  <td v-for="(cell, cellIndex) in row" :key="cellIndex">{{ cell }}</td>
                </tr>
                <tr v-if="visibleRows(index).length === 0">
                  <td :colspan="Math.max(section.columns.length, 1)" class="generated-no-results">
                    没有匹配的记录
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>

        <template v-else-if="section.kind === 'form'">
          <div class="generated-form-card">
            <h2>{{ section.title }}</h2>
            <p v-if="section.description">{{ section.description }}</p>
            <label v-for="field in section.fields" :key="field.name" class="generated-field">
              <span>{{ field.label }}</span>
              <NSelect
                v-if="field.field_type === 'select'"
                v-model:value="formValues[index][field.name]"
                :options="field.options.map((option) => ({ label: option, value: option }))"
                :placeholder="field.placeholder || '请选择'"
              />
              <NInput
                v-else
                v-model:value="formValues[index][field.name]"
                :type="field.field_type === 'email' ? 'text' : 'text'"
                :placeholder="field.placeholder || `请输入${field.label}`"
                :input-props="field.field_type === 'email' ? { type: 'email' } : undefined"
              />
            </label>
            <p v-if="formErrors[index]" class="generated-form-error" role="alert">
              {{ formErrors[index] }}
            </p>
            <p v-if="formFeedback[index]" class="generated-form-success" role="status">
              {{ formFeedback[index] }}
            </p>
            <NButton type="primary" @click="submitForm(index)">提交</NButton>
          </div>
        </template>

        <template v-else-if="section.kind === 'tabs'">
          <div class="generated-form-card">
            <h2>{{ section.title }}</h2>
            <p v-if="section.description">{{ section.description }}</p>
            <div class="generated-tabs" role="tablist">
              <button
                v-for="(tab, tabIndex) in section.tabs"
                :key="tabIndex"
                type="button"
                role="tab"
                :aria-selected="(activeTabs[index] ?? 0) === tabIndex"
                :class="{ active: (activeTabs[index] ?? 0) === tabIndex }"
                @click="activeTabs[index] = tabIndex"
              >
                {{ tab.title }}
              </button>
            </div>
            <p v-if="section.tabs[activeTabs[index] ?? 0]" class="generated-tab-content">
              {{ section.tabs[activeTabs[index] ?? 0].content }}
            </p>
          </div>
        </template>

        <template v-else>
          <div class="generated-callout">
            <span class="generated-card-icon">✳</span>
            <div>
              <h2>{{ section.title }}</h2>
              <p v-if="section.description">{{ section.description }}</p>
            </div>
          </div>
        </template>
      </section>
    </main>
    <footer class="generated-footer">AI 生成预览 · 演示数据仅保存在当前页面</footer>
  </div>
</template>

<style scoped>
.generated-app {
  --preview-accent: #7567e8;
  min-height: 100%;
  color: #24243a;
  background: #f6f7fb;
  font-family: Inter, "Segoe UI", sans-serif;
}

.generated-header {
  position: sticky;
  z-index: 2;
  top: 0;
  display: flex;
  min-height: 62px;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 0 5%;
  border-bottom: 1px solid #e8e9f1;
  background: rgb(255 255 255 / 94%);
  backdrop-filter: blur(12px);
}

.generated-brand,
.generated-nav,
.generated-nav button {
  display: flex;
  align-items: center;
}

.generated-brand {
  gap: 10px;
  color: #29283f;
  font-size: 15px;
  font-weight: 750;
  text-decoration: none;
}

.generated-mark,
.generated-card-icon {
  display: grid;
  width: 32px;
  height: 32px;
  place-items: center;
  border-radius: 10px;
  color: white;
  background: var(--preview-accent);
  font-weight: 700;
}

.generated-nav {
  gap: 6px;
}

.generated-nav button,
.generated-tabs button {
  border: 0;
  border-radius: 8px;
  padding: 8px 12px;
  color: #74748a;
  background: transparent;
  cursor: pointer;
  font: inherit;
}

.generated-nav button.active,
.generated-nav button:hover,
.generated-tabs button.active {
  color: var(--preview-accent);
  background: color-mix(in srgb, var(--preview-accent) 10%, white);
}

.generated-content {
  width: min(100% - 36px, 1000px);
  margin: 0 auto;
  padding: 34px 0;
}

.generated-section {
  scroll-margin-top: 80px;
  margin: 0 0 24px;
  border: 1px solid #e9eaf2;
  border-radius: 16px;
  padding: 24px;
  background: #fff;
  box-shadow: 0 8px 26px rgb(34 35 65 / 4%);
}

.generated-hero {
  border-radius: 14px;
  padding: clamp(24px, 6vw, 58px);
  background: linear-gradient(125deg, #f1efff, #f8f8fc);
}

.generated-eyebrow {
  color: var(--preview-accent);
  font-size: 11px;
  font-weight: 750;
  letter-spacing: 0.14em;
}

.generated-hero h1 {
  max-width: 700px;
  margin: 14px 0 10px;
  font-size: clamp(28px, 5vw, 48px);
  letter-spacing: -0.04em;
}

.generated-hero p,
.generated-section-heading p,
.generated-form-card > p,
.generated-cards p,
.generated-callout p {
  color: #77788b;
  line-height: 1.7;
}

.generated-section-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 16px;
}

.generated-section-heading h2,
.generated-form-card h2,
.generated-callout h2 {
  margin: 0;
  font-size: 20px;
}

.generated-section-heading p,
.generated-form-card > p,
.generated-callout p {
  margin: 6px 0 0;
}

.generated-metrics,
.generated-cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 12px;
}

.generated-metrics article,
.generated-cards article {
  min-width: 0;
  border: 1px solid #ececf3;
  border-radius: 12px;
  padding: 16px;
}

.generated-metrics article > span,
.generated-metrics small {
  display: block;
  color: #7e7e92;
  font-size: 12px;
}

.generated-metrics strong {
  display: block;
  margin: 10px 0;
  font-size: 27px;
}

.generated-cards h3 {
  margin: 14px 0 6px;
  font-size: 15px;
}

.generated-cards p {
  margin: 0;
  font-size: 13px;
}

.generated-table-wrap {
  overflow: auto;
}

.generated-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.generated-table th,
.generated-table td {
  border-bottom: 1px solid #eeeef4;
  padding: 12px;
  text-align: left;
  white-space: nowrap;
}

.generated-table th {
  color: #74748a;
  background: #fafafd;
}

.generated-no-results {
  color: #77788b;
  text-align: center !important;
}

.generated-filter {
  max-width: 220px;
}

.generated-form-card {
  max-width: 580px;
  margin: 0 auto;
}

.generated-field {
  display: grid;
  gap: 7px;
  margin: 16px 0;
  font-size: 13px;
  font-weight: 650;
}

.generated-form-error {
  color: #c33b4b;
}

.generated-form-success {
  color: #27855b;
}

.generated-tabs {
  display: flex;
  gap: 5px;
  margin-top: 18px;
  border-bottom: 1px solid #ececf3;
}

.generated-tabs button {
  border-radius: 8px 8px 0 0;
}

.generated-tab-content {
  min-height: 74px;
  padding: 16px;
  color: #64657a;
  line-height: 1.7;
}

.generated-callout {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  border: 1px solid color-mix(in srgb, var(--preview-accent) 22%, white);
  border-radius: 12px;
  padding: 18px;
  background: color-mix(in srgb, var(--preview-accent) 5%, white);
}

.generated-footer {
  padding: 10px 18px 22px;
  color: #9292a2;
  font-size: 11px;
  text-align: center;
}

@media (max-width: 640px) {
  .generated-header {
    align-items: flex-start;
    flex-direction: column;
    gap: 8px;
    padding: 12px 18px;
  }

  .generated-nav {
    width: 100%;
    overflow: auto;
  }

  .generated-nav button {
    flex: 0 0 auto;
  }

  .generated-content {
    width: min(100% - 24px, 1000px);
    padding-top: 16px;
  }

  .generated-section {
    padding: 16px;
  }

  .generated-section-heading {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
