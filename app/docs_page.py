"""Страница технической документации API (Swagger UI с тёмным оформлением) для разработчиков."""
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

DOCS_HTML = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Smart University — Документация API</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>🎓</text></svg>">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
<style>
:root {
  --bg: #0a1020; --panel: #111a2e; --panel-2: #172340; --border: #243252;
  --text: #e6edf7; --muted: #94a3c4; --accent: #38bdf8; --accent-2: #818cf8;
  --get: #3b82f6; --post: #22c55e; --patch: #f59e0b; --put: #a855f7; --delete: #ef4444;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0; color: var(--text); background: var(--bg);
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
  background-image:
    radial-gradient(900px 420px at 15% -5%, rgba(56,189,248,.16), transparent 60%),
    radial-gradient(800px 400px at 95% 0%, rgba(129,140,248,.18), transparent 60%);
  background-repeat: no-repeat;
}
a { color: var(--accent); }

/* ---------- Шапка ---------- */
.hero { max-width: 1180px; margin: 0 auto; padding: 56px 24px 8px; }
.badges { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 20px; }
.badge {
  font-size: 12px; font-weight: 600; letter-spacing: .02em; padding: 5px 11px; border-radius: 999px;
  color: var(--accent); background: rgba(56,189,248,.1); border: 1px solid rgba(56,189,248,.3);
}
.badge.alt { color: #a5b4fc; background: rgba(129,140,248,.1); border-color: rgba(129,140,248,.3); }
.hero h1 {
  margin: 0; font-size: clamp(2.2rem, 5vw, 3.6rem); line-height: 1.05; font-weight: 800; letter-spacing: -.03em;
  background: linear-gradient(90deg, #e0f2fe 0%, var(--accent) 45%, var(--accent-2) 100%);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.hero .subtitle { margin: 10px 0 0; font-size: clamp(1.05rem, 2vw, 1.35rem); font-weight: 500; color: #cbd5e1; }
.hero .lead { max-width: 720px; margin: 16px 0 0; color: var(--muted); line-height: 1.65; font-size: 1rem; }
.actions { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 26px; }
.btn-main, .btn-ghost {
  display: inline-flex; align-items: center; gap: 8px; padding: 11px 20px; border-radius: 10px;
  font-weight: 600; font-size: 14px; text-decoration: none; transition: transform .15s, box-shadow .15s, background .15s;
}
.btn-main { color: #06121f; background: linear-gradient(90deg, var(--accent), #7dd3fc); box-shadow: 0 8px 24px -8px rgba(56,189,248,.6); }
.btn-main:hover { transform: translateY(-2px); box-shadow: 0 12px 28px -8px rgba(56,189,248,.8); }
.btn-ghost { color: var(--text); background: rgba(255,255,255,.04); border: 1px solid var(--border); }
.btn-ghost:hover { background: rgba(255,255,255,.09); transform: translateY(-2px); }

/* ---------- Шаги ---------- */
.section-title { margin: 44px 0 14px; font-size: 13px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
.steps { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 14px; }
.step {
  position: relative; padding: 20px 20px 18px; border-radius: 14px; background: linear-gradient(180deg, var(--panel-2), var(--panel));
  border: 1px solid var(--border); transition: transform .2s, border-color .2s;
}
.step:hover { transform: translateY(-3px); border-color: rgba(56,189,248,.5); }
.step .num {
  width: 32px; height: 32px; border-radius: 9px; display: grid; place-items: center; font-weight: 800; font-size: 15px;
  color: #06121f; background: linear-gradient(135deg, var(--accent), var(--accent-2)); margin-bottom: 12px;
}
.step h3 { margin: 0 0 6px; font-size: 1rem; font-weight: 700; }
.step p { margin: 0; color: var(--muted); font-size: .9rem; line-height: 1.55; }
.step code, .legend code {
  font-family: 'JetBrains Mono', ui-monospace, Consolas, monospace; font-size: .8rem; color: var(--accent);
  background: rgba(56,189,248,.1); padding: 1px 6px; border-radius: 5px;
}
.legend { display: flex; flex-wrap: wrap; gap: 18px; margin-top: 18px; color: var(--muted); font-size: .88rem; }
.legend span { display: inline-flex; align-items: center; gap: 8px; }
.dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }

/* ---------- Swagger UI ---------- */
#api { max-width: 1180px; margin: 0 auto; padding: 0 24px 80px; }
.swagger-ui { color: var(--text); font-family: 'Inter', system-ui, sans-serif; }
.swagger-ui .topbar, .swagger-ui .info { display: none !important; }
.swagger-ui .wrapper { padding: 0 !important; max-width: none !important; }

/* панель Authorize и фильтр */
.swagger-ui .scheme-container {
  background: var(--panel) !important; border: 1px solid var(--border); border-radius: 14px;
  box-shadow: none !important; padding: 16px 20px !important; margin: 0 0 18px !important;
}
.swagger-ui .btn.authorize {
  color: #06121f !important; background: linear-gradient(90deg, var(--accent), #7dd3fc) !important; border: none !important;
  border-radius: 9px !important; font-weight: 700 !important; padding: 8px 16px !important; box-shadow: none !important;
}
.swagger-ui .btn.authorize svg { fill: #06121f !important; }
.swagger-ui .filter-container { margin: 0 0 14px; padding: 0; }
.swagger-ui .filter .operation-filter-input {
  width: 100%; margin: 0 !important; padding: 12px 16px !important; font-size: 14px;
  color: var(--text) !important; background: var(--panel) !important; border: 1px solid var(--border) !important; border-radius: 12px !important;
}
.swagger-ui .filter .operation-filter-input:focus { outline: none; border-color: var(--accent) !important; box-shadow: 0 0 0 3px rgba(56,189,248,.2); }

/* заголовки разделов */
.swagger-ui .opblock-tag-section { margin-bottom: 8px; }
.swagger-ui .opblock-tag {
  color: var(--text) !important; font-size: 1.15rem !important; font-weight: 700 !important;
  border-bottom: 1px solid var(--border) !important; padding: 14px 6px !important; margin: 18px 0 10px !important;
}
.swagger-ui .opblock-tag small { color: var(--muted) !important; font-weight: 400; }
.swagger-ui .opblock-tag:hover { background: rgba(255,255,255,.03) !important; }
.swagger-ui .opblock-tag svg, .swagger-ui .expand-operation svg, .swagger-ui .opblock-control-arrow svg,
.swagger-ui .model-toggle:after { fill: var(--muted) !important; }

/* карточки эндпоинтов */
.swagger-ui .opblock {
  border-radius: 12px !important; margin: 0 0 10px !important; background: var(--panel) !important;
  border: 1px solid var(--border) !important; box-shadow: 0 1px 0 rgba(255,255,255,.02) inset !important; overflow: hidden;
  transition: border-color .15s, transform .15s;
}
.swagger-ui .opblock:hover { transform: translateX(2px); }
.swagger-ui .opblock .opblock-summary { border: none !important; padding: 8px 12px !important; }
.swagger-ui .opblock .opblock-summary-method {
  min-width: 74px !important; border-radius: 8px !important; font-size: 12px !important; font-weight: 700 !important;
  letter-spacing: .04em; text-shadow: none !important; padding: 7px 0 !important;
}
.swagger-ui .opblock .opblock-summary-path, .swagger-ui .opblock .opblock-summary-path__deprecated {
  color: var(--text) !important; font-family: 'JetBrains Mono', ui-monospace, Consolas, monospace !important; font-size: 13.5px !important; font-weight: 500 !important;
}
.swagger-ui .opblock .opblock-summary-description { color: var(--muted) !important; font-size: 13px !important; }
.swagger-ui .opblock.opblock-get { border-left: 4px solid var(--get) !important; background: linear-gradient(90deg, rgba(59,130,246,.08), var(--panel) 40%) !important; }
.swagger-ui .opblock.opblock-post { border-left: 4px solid var(--post) !important; background: linear-gradient(90deg, rgba(34,197,94,.08), var(--panel) 40%) !important; }
.swagger-ui .opblock.opblock-patch { border-left: 4px solid var(--patch) !important; background: linear-gradient(90deg, rgba(245,158,11,.09), var(--panel) 40%) !important; }
.swagger-ui .opblock.opblock-put { border-left: 4px solid var(--put) !important; }
.swagger-ui .opblock.opblock-delete { border-left: 4px solid var(--delete) !important; }
.swagger-ui .opblock.opblock-get .opblock-summary-method { background: var(--get) !important; }
.swagger-ui .opblock.opblock-post .opblock-summary-method { background: var(--post) !important; }
.swagger-ui .opblock.opblock-patch .opblock-summary-method { background: var(--patch) !important; }
.swagger-ui .opblock.opblock-put .opblock-summary-method { background: var(--put) !important; }
.swagger-ui .opblock.opblock-delete .opblock-summary-method { background: var(--delete) !important; }
.swagger-ui .authorization__btn svg { fill: var(--muted) !important; }

/* раскрытая карточка */
.swagger-ui .opblock .opblock-section-header {
  background: rgba(255,255,255,.03) !important; box-shadow: none !important; border-bottom: 1px solid var(--border);
}
.swagger-ui .opblock .opblock-section-header h4, .swagger-ui .opblock .opblock-section-header label,
.swagger-ui .opblock-description-wrapper p, .swagger-ui .opblock-external-docs-wrapper p,
.swagger-ui .opblock-title_normal, .swagger-ui .opblock-title_normal p,
.swagger-ui .parameter__name, .swagger-ui .parameter__type, .swagger-ui .parameter__in, .swagger-ui .parameter__extension,
.swagger-ui table thead tr th, .swagger-ui table thead tr td, .swagger-ui table tbody tr td,
.swagger-ui .response-col_status, .swagger-ui .response-col_description, .swagger-ui .response-col_links,
.swagger-ui .responses-inner h4, .swagger-ui .responses-inner h5, .swagger-ui .tab li,
.swagger-ui .renderedMarkdown p, .swagger-ui .markdown p, .swagger-ui label,
.swagger-ui .model-title, .swagger-ui .model, .swagger-ui .prop-type, .swagger-ui .prop-format,
.swagger-ui section.models h4, .swagger-ui .errors-wrapper, .swagger-ui .response-control-media-type__accept-message {
  color: var(--text) !important;
}
.swagger-ui .opblock-description-wrapper p, .swagger-ui .renderedMarkdown p { color: #cbd5e1 !important; line-height: 1.6; }
.swagger-ui .parameter__name.required span, .swagger-ui .parameter__name.required:after { color: #f87171 !important; }
.swagger-ui .parameter__type, .swagger-ui .prop-format { color: var(--muted) !important; }
.swagger-ui table thead tr th, .swagger-ui table thead tr td { border-bottom: 1px solid var(--border) !important; color: var(--muted) !important; font-weight: 600; }
.swagger-ui .markdown code, .swagger-ui .renderedMarkdown code {
  color: var(--accent) !important; background: rgba(56,189,248,.1) !important; border-radius: 5px; padding: 1px 6px; font-weight: 500;
}
.swagger-ui .responses-table .response-col_status { font-weight: 700; }
.swagger-ui .responses-table tr.response:hover { background: rgba(255,255,255,.02); }

/* поля ввода */
.swagger-ui input[type=text], .swagger-ui input[type=password], .swagger-ui input[type=email], .swagger-ui input[type=file],
.swagger-ui select, .swagger-ui textarea {
  color: var(--text) !important; background: #0a1020 !important; border: 1px solid var(--border) !important;
  border-radius: 8px !important; padding: 8px 12px !important; font-family: 'JetBrains Mono', ui-monospace, Consolas, monospace !important; font-size: 13px !important;
}
.swagger-ui input:focus, .swagger-ui textarea:focus, .swagger-ui select:focus { outline: none !important; border-color: var(--accent) !important; box-shadow: 0 0 0 3px rgba(56,189,248,.18); }
.swagger-ui textarea.curl { color: #cbd5e1 !important; }

/* кнопки */
.swagger-ui .btn {
  border-radius: 8px !important; font-weight: 600 !important; box-shadow: none !important;
  color: var(--text) !important; background: transparent !important; border: 1px solid var(--border) !important;
}
.swagger-ui .btn:hover { background: rgba(255,255,255,.06) !important; }
.swagger-ui .btn.execute { color: #06121f !important; background: var(--accent) !important; border: none !important; }
.swagger-ui .btn.execute:hover { background: #7dd3fc !important; }
.swagger-ui .btn.cancel { color: #fca5a5 !important; border-color: rgba(239,68,68,.5) !important; }
.swagger-ui .try-out__btn { border-color: var(--accent) !important; color: var(--accent) !important; }
.swagger-ui .btn-clear { color: var(--muted) !important; }

/* код и ответы */
.swagger-ui .highlight-code > .microlight, .swagger-ui pre.microlight, .swagger-ui .opblock-body pre.microlight {
  background: #070c18 !important; border: 1px solid var(--border); border-radius: 10px !important;
  font-family: 'JetBrains Mono', ui-monospace, Consolas, monospace !important; font-size: 12.5px !important;
}
.swagger-ui .copy-to-clipboard { background: var(--panel-2) !important; border-radius: 6px; }
.swagger-ui .responses-table.live-responses-table .response .response-col_status { color: var(--accent) !important; }

/* модели (схемы) */
.swagger-ui section.models { background: var(--panel) !important; border: 1px solid var(--border) !important; border-radius: 14px !important; }
.swagger-ui section.models.is-open h4 { border-bottom: 1px solid var(--border) !important; }
.swagger-ui section.models .model-container { background: rgba(255,255,255,.03) !important; border-radius: 10px; }
.swagger-ui .model-box { background: transparent !important; }
.swagger-ui .model-title, .swagger-ui .model .property.primitive { color: var(--text) !important; }
.swagger-ui .model .property.primitive { color: var(--muted) !important; }

/* окно Authorize */
.swagger-ui .dialog-ux .backdrop-ux { background: rgba(3,7,18,.75) !important; backdrop-filter: blur(4px); }
.swagger-ui .dialog-ux .modal-ux {
  background: var(--panel) !important; border: 1px solid var(--border) !important; border-radius: 16px !important;
  box-shadow: 0 30px 80px -20px rgba(0,0,0,.8) !important; color: var(--text) !important;
}
.swagger-ui .dialog-ux .modal-ux-header { border-bottom: 1px solid var(--border) !important; }
.swagger-ui .dialog-ux .modal-ux-header h3, .swagger-ui .dialog-ux .modal-ux-content h4,
.swagger-ui .dialog-ux .modal-ux-content p, .swagger-ui .dialog-ux .modal-ux-content label,
.swagger-ui .auth-container h4, .swagger-ui .auth-container .wrapper { color: var(--text) !important; }
.swagger-ui .auth-container { border-bottom: 1px solid var(--border) !important; }
.swagger-ui .dialog-ux .modal-ux-header .close-modal svg { fill: var(--muted) !important; }

/* скроллбар */
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: var(--bg); }
::-webkit-scrollbar-thumb { background: #26365a; border-radius: 8px; }
::-webkit-scrollbar-thumb:hover { background: #36497a; }

.footer { text-align: center; color: var(--muted); font-size: 13px; padding: 0 24px 40px; }
@media (max-width: 640px) {
  .hero { padding-top: 36px; }
  .swagger-ui .opblock .opblock-summary-description { display: none; }
}
</style>
</head>
<body>
<header class="hero">
  <div class="badges">
    <span class="badge">API v2.0.0</span>
    <span class="badge alt">FastAPI</span>
    <span class="badge alt">PostgreSQL</span>
    <span class="badge alt">JWT · bcrypt</span>
    <span class="badge alt">Docker</span>
  </div>
  <h1>Smart University</h1>
  <p class="subtitle">Система бронирования лабораторного оборудования</p>
  <p class="lead">
    Студенты и преподаватели бронируют оборудование за несколько секунд, система сама исключает двойные брони,
    а администратор подтверждает заявки. О решении пользователь узнаёт из уведомления.
  </p>
  <div class="actions">
    <a class="btn-main" href="#api">Открыть эндпоинты ↓</a>
    <a class="btn-ghost" href="/redoc" target="_blank" rel="noopener">📖 ReDoc</a>
    <a class="btn-ghost" href="/openapi.json" target="_blank" rel="noopener">📊 openapi.json</a>
  </div>

  <div class="section-title">Как это работает</div>
  <div class="steps">
    <div class="step"><div class="num">1</div><h3>Регистрация</h3>
      <p><code>POST /users</code>: создайте аккаунт и запомните свой <code>id</code>. Для входа используйте <code>POST /auth/login</code>.</p></div>
    <div class="step"><div class="num">2</div><h3>Выбор оборудования</h3>
      <p>Посмотрите каталог и свободные слоты: <code>GET /equipment/{id}/availability</code>.</p></div>
    <div class="step"><div class="num">3</div><h3>Бронирование</h3>
      <p><code>POST /reservations</code> с токеном (или с вашим <code>user_id</code>, если включён открытый режим). При пересечении времени вернётся <code>409</code>.</p></div>
    <div class="step"><div class="num">4</div><h3>Решение и уведомление</h3>
      <p>Администратор (кнопка <b>Authorize</b>) подтверждает или отклоняет заявку, пользователь видит результат в уведомлениях.</p></div>
  </div>
  <div class="legend">
    <span><i class="dot" style="background:var(--post)"></i> Открыто: регистрация, каталог, свободное время</span>
    <span><i class="dot" style="background:var(--patch)"></i> 🔒 Только администратор: подтверждение заявок, справочники, роли, статистика</span>
  </div>
  <div class="section-title" style="margin-top:40px">Интерактивная документация</div>
</header>

<main id="api"><div id="swagger-ui"></div></main>
<div class="footer">Smart University · учебный проект · FastAPI + PostgreSQL</div>

<script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
<script>
  SwaggerUIBundle({
    url: '/openapi.json',
    dom_id: '#swagger-ui',
    deepLinking: true,
    filter: true,
    docExpansion: 'none',
    persistAuthorization: true,
    displayRequestDuration: true,
    tryItOutEnabled: true,
    defaultModelsExpandDepth: 0,
    tagsSorter: 'alpha',
    syntaxHighlight: { theme: 'monokai' }
  });
</script>
</body>
</html>
"""


@router.get("/docs", include_in_schema=False)
async def custom_swagger_ui_html() -> HTMLResponse:
    return HTMLResponse(content=DOCS_HTML)
