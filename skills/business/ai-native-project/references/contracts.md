# Контракты AI-native проекта

Используй эти шаблоны как поля данных, а не как обязательный объём текста. Заполняй только то, что помогает принять решение или выполнить работу.

## Уровни структуры

### Starter: один workflow, один пилот

```text
Project.md
Context.md
Workflows.md
Backlog.md
Experiments.md
Artifacts/
```

### Expanded: несколько workflows или команда

```text
Project/
|-- CLAUDE.md
|-- README.md
|-- Project.md
|-- Context.md
|-- Current_State.md
|-- Decisions.md
|-- Workflows/FLOW-001.md
|-- Gaps/GAP-001.md
|-- Pilots/PILOT-001.md
|-- Evidence/EVID-001.md
|-- Research/
|-- Artifacts/
`-- Results/
```

`CLAUDE.md` задаёт агенту границы и правила работы, но не дублирует бизнес-память. `README.md` служит навигацией. `Current_State.md` содержит только актуальный снимок.

## PROJECT — пульт управления

```markdown
# Project

Outcome:
Business metric:
Sponsor:
Process owner:
Scope:
Out of scope:
Active FLOW:
Active GAP:
Active PILOT:
Current stage:
Main risk:
Next action:
Owner:
Due date:
Decision gate:
```

В `Project` не ведётся хронология. После каждого значимого изменения обновляй текущий stage, active pilot, next action, owner и date.

## CONTEXT — устойчивые факты

Храни:

- бизнес-модель и цель проекта;
- участников, роли и полномочия;
- системы и канонические источники данных;
- словарь терминов;
- правила, ограничения и data policy;
- проверенные факты и ссылки на источники;
- утверждённые архитектурные границы.

Не храни здесь поток встреч, неподтверждённые идеи и список задач.

## FLOW — контракт реальной работы

```markdown
## FLOW-001 — Название

Actor:
Owner:
Trigger:
Input:
Current steps:
Systems:
Decisions made by human:
Output:
Consumer of output:
Baseline time:
Baseline quality/error rate:
Frequency:
Risks and data restrictions:
Observed examples:
```

Хороший FLOW ограничен одним наблюдаемым началом и одним проверяемым результатом.

## GAP — подтверждённый разрыв

```markdown
## GAP-001 — Название

Linked FLOW:
Actor affected:
Observed symptom:
Where it occurs:
Frequency:
Cost or consequence:
Evidence/source:
Current workaround:
Owner:
Safe to test:
Priority rationale:
Status: inbox | validated | selected | rejected
Next action:
```

Gap описывает проблему без преждевременного решения. «Сделать AI-бота» не является gap.

### Быстрая приоритизация GAP

Оцени от 0 до 2:

- частота;
- цена ошибки или задержки;
- возможность измерить эффект за 3–10 дней;
- наличие владельца и участников;
- низкая стоимость и обратимость проверки.

Выбирай один из самых сильных gaps, но учитывай зависимости, безопасность и текущий ресурс клиента. Не запускай больше 1–2 пилотов одновременно без отдельной причины.

## PILOT — ограниченная проверка

```markdown
## PILOT-001 — Название

Linked FLOW:
Linked GAP:
Hypothesis:
Minimal bridge:
Participants:
Owner:
Duration:
Sample size:
Baseline:
Target:
Primary metric:
Supporting metrics:
Input and allowed data:
Output:
Human approval point:
Operational limits:
Known errors:
Logging:
Rollback/recovery:
Stop conditions:
Out of scope:
Status: design | ready | running | measuring | decided
Next review:
```

Target всегда помечается как гипотеза. Для production-интеграции отдельно зафиксируй права, идемпотентность, retries, fail-closed поведение, мониторинг и владельца восстановления.

## EVID — фактический эффект

```markdown
## EVID-001 — Название

Linked PILOT:
Period:
Sample:
Baseline result:
After result:
Manual steps before/after:
Time before/after:
Errors and major corrections:
Adoption/usage:
Author interventions:
Business outcome signal:
Incidents:
Participant feedback:
Limitations and confounders:
Confidence: low | medium | high
Conclusion:
```

Evidence должно позволять отличить реальный эффект от демонстрации, novelty effect и ручной работы консультанта за кулисами.

## DECISION — Scale, Pivot или Kill

```markdown
## DEC-001 — Название

Date:
Linked EVID:
Decision: Scale | Pivot | Kill
Reason:
Accepted risk:
Owner:
Next action:
Due date:
Revisit trigger:
```

## Рекомендуемый ритм

- Kickoff: заполнить PROJECT, CONTEXT и первый FLOW.
- Диагностика: собрать 5–10 gaps и подтвердить источниками.
- Pilot design: выбрать один gap, зафиксировать PILOT и baseline.
- Каждый кейс: логировать только результат, ошибку, вмешательство или значимую обратную связь.
- Еженедельно: 30 минут со sponsor — метрика, риск, next action.
- Через 3–10 рабочих дней: собрать EVID и принять Scale/Pivot/Kill.
- После повторяемого результата: оформить case и только затем обновить общую методологию.

## Проверка качества проекта

Проект управляем, если на следующие вопросы можно ответить за две минуты:

1. Какой бизнес-результат меняется?
2. Какой конкретный FLOW сейчас в фокусе?
3. Какой подтверждённый GAP выбран и на основании чего?
4. Какой PILOT идёт, кто владелец и где human approval?
5. Какой baseline, target и фактический результат?
6. Когда и кем будет принято Scale/Pivot/Kill?
7. Какое одно следующее действие, владелец и дата?

Если ответа нет, сначала восстанови этот контракт, а не добавляй новый инструмент или агента.
