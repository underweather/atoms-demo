<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { NButton, NInput, NSelect } from 'naive-ui'
import type { AppSpec, TodoItem } from '../types/project'
import { fetchPreviewState, updatePreviewState } from '../api/projects'

const props = defineProps<{
  spec: AppSpec
  persistenceKey?: string
  projectId?: string
  versionId?: string
  initialTodoItems?: TodoItem[]
}>()
const activeNavigation = ref(0)
const activeTabs = ref<Record<number, number>>({})
const tableFilters = ref<Record<number, string>>({})
const formValues = ref<Record<number, Record<string, string>>>({})
const formFeedback = ref<Record<number, string>>({})
const formErrors = ref<Record<number, string>>({})
type Board = Array<Array<number>>
const board = ref<Board>(createInitialBoard())
const score = ref(0)
const todoText = ref('')
const todoItems = ref<TodoItem[]>([])

const appText = computed(() =>
  [
    props.spec.title,
    props.spec.description,
    ...props.spec.navigation,
    ...props.spec.sections.flatMap((section) => [
      section.title,
      section.description ?? '',
      ...section.items.map((item) => `${item.title} ${item.description ?? ''}`),
    ]),
  ].join(' ').toLocaleLowerCase(),
)
const is2048 = computed(() => /2048|二零四八/.test(appText.value))
const isTodo = computed(() =>
  /(todo|to-do|待办|事项清单|任务清单)/.test(appText.value),
)

function createEmptyBoard(): Board {
  return Array.from({ length: 4 }, () => Array(4).fill(0))
}

function addRandomTile(input: Board): Board {
  const empty: Array<[number, number]> = []
  input.forEach((row, rowIndex) => {
    row.forEach((value, columnIndex) => {
      if (value === 0) empty.push([rowIndex, columnIndex])
    })
  })
  if (!empty.length) return input
  const [rowIndex, columnIndex] = empty[Math.floor(Math.random() * empty.length)]
  input[rowIndex][columnIndex] = Math.random() < 0.9 ? 2 : 4
  return input
}

function createInitialBoard(): Board {
  return addRandomTile(addRandomTile(createEmptyBoard()))
}

function mergeLine(line: number[]): { line: number[]; points: number } {
  const compact = line.filter((value) => value !== 0)
  const merged: number[] = []
  let points = 0
  for (let index = 0; index < compact.length; index += 1) {
    if (compact[index] === compact[index + 1]) {
      const value = compact[index] * 2
      merged.push(value)
      points += value
      index += 1
    } else {
      merged.push(compact[index])
    }
  }
  while (merged.length < 4) merged.push(0)
  return { line: merged, points }
}

function moveBoard(input: Board, direction: 'left' | 'right' | 'up' | 'down'): {
  board: Board
  changed: boolean
  points: number
} {
  const output = createEmptyBoard()
  let points = 0
  if (direction === 'left' || direction === 'right') {
    input.forEach((row, rowIndex) => {
      const source = direction === 'left' ? row : [...row].reverse()
      const result = mergeLine(source)
      const target = direction === 'left' ? result.line : [...result.line].reverse()
      output[rowIndex] = target
      points += result.points
    })
  } else {
    for (let columnIndex = 0; columnIndex < 4; columnIndex += 1) {
      const column = input.map((row) => row[columnIndex])
      const source = direction === 'up' ? column : [...column].reverse()
      const result = mergeLine(source)
      const target = direction === 'up' ? result.line : [...result.line].reverse()
      target.forEach((value, rowIndex) => {
        output[rowIndex][columnIndex] = value
      })
      points += result.points
    }
  }
  const changed = JSON.stringify(input) !== JSON.stringify(output)
  return { board: output, changed, points }
}

function move2048(direction: 'left' | 'right' | 'up' | 'down'): void {
  if (!is2048.value) return
  const result = moveBoard(board.value, direction)
  if (!result.changed) return
  board.value = addRandomTile(result.board)
  score.value += result.points
}

function restart2048(): void {
  board.value = createInitialBoard()
  score.value = 0
}

function todoStorageKey(): string {
  return `atoms-todo:${props.persistenceKey ?? props.spec.title}`
}

function loadTodos(): void {
  if (!isTodo.value) return
  if (props.initialTodoItems) {
    todoItems.value = [...props.initialTodoItems]
  }
  if (props.projectId && props.versionId) {
    void fetchPreviewState(props.projectId, props.versionId)
      .then((state) => {
        todoItems.value = state.todo_items
      })
      .catch(() => {
        // Keep the browser cache fallback below if the preview-state endpoint is unavailable.
      })
  }
  try {
    const saved = window.localStorage.getItem(todoStorageKey())
    todoItems.value = saved ? JSON.parse(saved) as TodoItem[] : []
  } catch {
    todoItems.value = []
  }
}

function saveTodos(): void {
  window.localStorage.setItem(todoStorageKey(), JSON.stringify(todoItems.value))
  if (props.projectId && props.versionId) {
    void updatePreviewState(props.projectId, props.versionId, {
      todo_items: todoItems.value,
    }).catch(() => undefined)
  }
}

function addTodo(): void {
  const text = todoText.value.trim()
  if (!text) return
  todoItems.value.push({
    id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
    text,
    completed: false,
  })
  todoText.value = ''
  saveTodos()
}

function handleTodoEnter(event: KeyboardEvent): void {
  if (event.key !== 'Enter' || event.shiftKey) return
  event.preventDefault()
  addTodo()
}

function toggleTodo(id: string): void {
  const item = todoItems.value.find((todo) => todo.id === id)
  if (!item) return
  item.completed = !item.completed
  saveTodos()
}

function deleteTodo(id: string): void {
  todoItems.value = todoItems.value.filter((todo) => todo.id !== id)
  saveTodos()
}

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
    restart2048()
    loadTodos()
  },
  { immediate: true, deep: true },
)

watch(
  () => props.persistenceKey,
  () => loadTodos(),
)

function handleGameKey(event: KeyboardEvent): void {
  if (!is2048.value) return
  const directionByKey: Record<string, 'left' | 'right' | 'up' | 'down'> = {
    ArrowLeft: 'left',
    ArrowRight: 'right',
    ArrowUp: 'up',
    ArrowDown: 'down',
  }
  const direction = directionByKey[event.key]
  if (!direction) return
  event.preventDefault()
  move2048(direction)
}

onMounted(() => window.addEventListener('keydown', handleGameKey))
onUnmounted(() => window.removeEventListener('keydown', handleGameKey))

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
    <section v-if="is2048" class="game-2048" aria-label="2048 游戏">
      <div class="game-2048-heading">
        <div>
          <span class="game-2048-kicker">INTERACTIVE PREVIEW</span>
          <h1>2048</h1>
        </div>
        <div class="game-2048-actions">
          <strong>分数 {{ score }}</strong>
          <NButton type="primary" @click="restart2048">重开</NButton>
        </div>
      </div>
      <p class="game-2048-help">使用键盘方向键移动方块；相同数字合并后计分。</p>
      <div class="game-2048-board" role="grid" aria-label="4 行 4 列 2048棋盘">
        <div
          v-for="(value, index) in board.flat()"
          :key="index"
          class="game-2048-cell"
          :class="value ? `tile-${value}` : 'tile-empty'"
          role="gridcell"
        >
          {{ value || '' }}
        </div>
      </div>
    </section>
    <section v-else-if="isTodo" class="todo-preview" aria-label="待办事项">
      <div class="todo-heading">
        <span class="game-2048-kicker">INTERACTIVE PREVIEW</span>
        <h1>{{ spec.title || '待办事项' }}</h1>
      </div>
      <form class="todo-form" @submit.prevent="addTodo">
        <textarea
          class="todo-input"
          maxlength="500"
          rows="3"
          v-model="todoText"
          placeholder="输入待办事项"
          aria-label="待办事项"
          autocomplete="off"
          @keydown.enter="handleTodoEnter"
        />
        <button class="todo-add-button" type="submit">添加</button>
      </form>
      <div v-if="todoItems.length" class="todo-list">
        <label v-for="todo in todoItems" :key="todo.id" class="todo-item">
          <input
            type="checkbox"
            :checked="todo.completed"
            @change="toggleTodo(todo.id)"
          />
          <span :class="{ completed: todo.completed }">{{ todo.text }}</span>
          <button type="button" @click.prevent="deleteTodo(todo.id)">删除</button>
        </label>
      </div>
      <p v-else class="todo-empty">还没有待办事项，先添加一条吧。</p>
    </section>
    <template v-else>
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
    </template>
    <footer class="generated-footer">AI 生成预览 · 待办数据保存在浏览器；2048 状态保存在当前页面</footer>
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

.game-2048,
.todo-preview {
  width: min(100% - 32px, 820px);
  margin: 0 auto;
  padding: 24px 0;
}

.game-2048-heading,
.todo-heading,
.game-2048-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.game-2048-heading h1,
.todo-heading h1 {
  margin: 4px 0 0;
  color: #29283f;
  font-size: 38px;
  letter-spacing: -0.04em;
}

.game-2048-kicker {
  color: var(--preview-accent);
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.14em;
}

.game-2048-actions strong {
  min-width: 82px;
  color: #4c4b60;
  text-align: right;
}

.game-2048-help {
  margin: 14px 0;
  color: #77788b;
  font-size: 13px;
}

.game-2048-board {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  width: 100%;
  aspect-ratio: 1;
  border-radius: 16px;
  padding: 10px;
  background: #b8ad9d;
  box-sizing: border-box;
  touch-action: none;
}

.game-2048-cell {
  display: grid;
  place-items: center;
  border-radius: 10px;
  color: #776e65;
  background: #cdc1b4;
  font-size: clamp(22px, 7vw, 42px);
  font-weight: 800;
}

.game-2048-cell.tile-empty {
  background: rgb(238 228 218 / 35%);
}

.game-2048-cell.tile-2 { color: #776e65; background: #eee4da; }
.game-2048-cell.tile-4 { color: #776e65; background: #ede0c8; }
.game-2048-cell.tile-8 { color: #f9f6f2; background: #f2b179; }
.game-2048-cell.tile-16 { color: #f9f6f2; background: #f59563; }
.game-2048-cell.tile-32 { color: #f9f6f2; background: #f67c5f; }
.game-2048-cell.tile-64 { color: #f9f6f2; background: #f65e3b; }
.game-2048-cell.tile-128 { color: #f9f6f2; background: #edcf72; }
.game-2048-cell.tile-256 { color: #f9f6f2; background: #edcc61; }
.game-2048-cell.tile-512 { color: #f9f6f2; background: #edc850; }
.game-2048-cell.tile-1024 { color: #f9f6f2; background: #edc53f; font-size: clamp(18px, 5vw, 34px); }
.game-2048-cell.tile-2048 { color: #f9f6f2; background: #edc22e; font-size: clamp(18px, 5vw, 34px); }

.todo-preview {
  width: 100%;
  max-width: none;
  min-height: 420px;
  margin: 0;
  padding: 34px clamp(24px, 5vw, 64px);
  box-sizing: border-box;
}

.todo-heading h1 {
  max-width: 100%;
  width: 100%;
  font-size: clamp(28px, 4vw, 48px);
  line-height: 1.12;
  text-align: center;
  white-space: normal;
  overflow-wrap: anywhere;
}

.todo-heading {
  align-items: center;
  flex-direction: column;
  justify-content: center;
  gap: 8px;
}

.todo-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 96px;
  gap: 10px;
  margin: 22px 0 16px;
  align-items: stretch;
}

.todo-input {
  width: 100%;
  min-height: 96px;
  max-height: 240px;
  box-sizing: border-box;
  border: 1px solid #d9dae6;
  border-radius: 10px;
  outline: none;
  padding: 14px 16px;
  color: #29283f;
  background: #fff;
  font: 15px/1.6 Inter, "Segoe UI", sans-serif;
  resize: vertical;
}

.todo-input::placeholder {
  color: #9a9aaa;
}

.todo-input:focus {
  border-color: var(--preview-accent);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--preview-accent) 12%, transparent);
}

.todo-add-button {
  align-self: stretch;
  min-height: 96px;
  border: 0;
  border-radius: 10px;
  padding: 0 18px;
  color: #fff;
  background: var(--preview-accent);
  cursor: pointer;
  font: 14px/1 Inter, "Segoe UI", sans-serif;
}

@media (max-width: 640px) {
  .todo-form {
    grid-template-columns: 1fr;
  }

  .todo-add-button {
    min-height: 44px;
  }
}

.todo-list {
  display: grid;
  gap: 8px;
}

.todo-item {
  display: grid;
  grid-template-columns: 18px 1fr auto;
  align-items: center;
  gap: 10px;
  border: 1px solid #e7e7ef;
  border-radius: 10px;
  padding: 12px;
  background: #fff;
}

.todo-item input {
  width: 16px;
  height: 16px;
}

.todo-item span {
  color: #353547;
}

.todo-item span.completed {
  color: #9999a7;
  text-decoration: line-through;
}

.todo-item button {
  border: 0;
  border-radius: 7px;
  padding: 7px 9px;
  color: #a33f52;
  background: #fff1f4;
  cursor: pointer;
}

.todo-empty {
  border: 1px dashed #dedee8;
  border-radius: 10px;
  padding: 30px 12px;
  color: #9292a2;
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
