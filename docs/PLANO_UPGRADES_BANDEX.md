# Blueprint Mestre de Upgrades — Sistema Bandex ERP

**Repositório-alvo:** `C:\Users\pedro\PycharmProjects\Bandex`  
**Branch / Commit Base Verificado:** `master` @ `f45d711` (`fix(deploy): aceita DJANGO_SECRET_KEY de 256 bits (32+ chars) gerada pelo Render`)  
**Natureza deste Documento:** Especificação cirúrgica de **18 upgrades em 4 Ondas** (`UPG-01` a `UPG-18`), redigida em português para execução sequencial, autônoma e sem ambiguidade por um modelo executor menor e mais econômico.  
**Nota de Escopo:** Este arquivo consolida a auditoria completa de Backend, Arquitetura, Banco de Dados, Frontend/UX, Design System, Acessibilidade, Performance, Observabilidade e DevOps. Para detalhes visuais e wireframes internos do almoxarifado, trabalha em conjunto com [`docs/PLANO_REESTRUTURACAO_MODULO_ESTOQUE.md`](PLANO_REESTRUTURACAO_MODULO_ESTOQUE.md) (ver Seção 3).

---

## Baseline Técnico Verificado

| Dimensão | Estado Atual Confirmado |
| :--- | :--- |
| **Stack Web** | Python 3.12+ (Docker `python:3.12-slim`), Django 6.1 (`Django>=6.1.2`), WhiteNoise, Gunicorn (`WEB_CONCURRENCY=1`, `GUNICORN_THREADS=4`) |
| **Banco de Dados** | SQLite local (`db.sqlite3`) + PostgreSQL em produção via `dj-database-url` e `psycopg[binary]` |
| **Frontend Atual** | 34 templates HTML + 5 arquivos JS estáticos (`static/js/*.js`), Tailwind Play CDN (`base.html:12` e `monitor_estudante.html:8`), Alpine.js `3.14.9` (SRI), Chart.js `4.4.8` (SRI) |
| **Ciência de Dados & Relatórios** | LightGBM (modelos nativos `.txt` + verificação SHA-256), SciPy HiGHS (`scipy.optimize.milp` + `csc_matrix`), `numpy`, `pandas`, `scikit-learn`, `Pillow`, `qrcode`, `openpyxl`, `reportlab` |
| **Suíte de Testes** | 19 módulos em `core/tests/` (141 testes no baseline) |
| **Hospedagem Alvo (`render.yaml`)** | Render Free Web Service (512 MB RAM, disco efêmero sem Persistent Disk) + Render Postgres Free + healthcheck `/healthz/` |

---

## Seção 0 — Protocolo Obrigatório para o Modelo Executor ("Leia Antes de Alterar Qualquer Linha")

> **IMPORTANTE:** Execute **exatamente 1 upgrade (`UPG-XX`) por sessão/tarefa**, respeitando as dependências do Roadmap. Nunca improvise arquitetura paralela nem ignore as 10 Regras Invioláveis abaixo.

### 0.1. As 10 Regras Invioláveis do Bandex

1. **R1 — Ledgers Estritamente Imutáveis (`ImmutableLedgerModel` em `core/models.py:34-60`):**
   - `LogAcessoBandejao`, `TransacaoFinanceira` e `MovimentacaoEstoque` herdam de `ImmutableLedgerModel`, que bloqueia `save()` de atualização, `delete()`, `.update()` e `.bulk_update()`.
   - **Proibido** tentar alterar ou apagar registros existentes desses modelos. Toda reversão/estorno DEVE ser **append-only** (novo registro compensatório ou novo modelo de estorno `OneToOneField` vinculado ao registro original).
2. **R2 — Matrícula Estrita como String (`core/validators.py` + `core/models.py:117-123`):**
   - `Estudante.matricula` é `CharField(max_length=11)` com `validar_matricula_estrita` (`1` a `11` dígitos numéricos exatos). `'1' != '00000000001'`.
   - Nunca converter matrícula para `int` (em Python, importação CSV/XLSX ou JS). Em exportações CSV/XLSX, forçar formato texto para preservar zeros à esquerda.
3. **R3 — Sintaxe de Constraints do Django 6.1:**
   - Usar obrigatoriamente `models.CheckConstraint(condition=Q(...), name="...")` (NUNCA usar `check=`, removido no Django 6.1).
   - Usar `models.UniqueConstraint(fields=[...], condition=Q(...), name="...")` quando aplicável.
4. **R4 — Guardrails de Segurança Obrigatórios (`core/tests/test_security_audit.py`):**
   - **ZERO** `|safe` nos templates.
   - **ZERO** `{% autoescape off %}` nos templates.
   - **ZERO** `x-html=` (Alpine) ou `innerHTML` sem `BandexUtils.escapeHtml()`.
   - **OBRIGATÓRIO** `rel="noopener noreferrer"` em todo `<a ... target="_blank">`.
   - **ZERO** `joblib.load` / `pickle.loads`. Modelos ML só em formato texto nativo com manifesto SHA-256 verificado via `hmac.compare_digest`.
   - **ZERO** senhas hardcoded de seed (`admin123`, `operador123`, `caixa123`) no código-fonte de comandos/migrations.
   - **OBRIGATÓRIO** sanitizar células textuais contra *CSV/Excel Formula Injection* (prefixos `=`, `+`, `-`, `@`, `|`, `\t`, `\r`, `\n`) em todo export CSV/XLSX novo.
   - **OBRIGATÓRIO** `PerfilFuncionario.pode_acessar_catraca` permanecer `default=False`; `FuncionarioUpdateForm` impedir não-superuser de editar/trocar senha de superuser.
   - **PROIBIDO** expor `str(e)` de exceções internas não tratadas ao usuário final; usar `logger.exception(...)` + mensagem amigável.
5. **R5 — Linguagem Clara na Interface (Sem Termo Técnico Cru ou Abreviação):**
   - Na UI visível ao usuário/operador, evitar siglas técnicas sem contexto ou abreviações truncadas (`"FEFO"`, `"Ledger"`, `"MILP"`, `"BOM"`, `"FTP"`, `"2ºs"`). Preferir português claro: *"Ordem de Validade"*, *"Livro de Movimentações"*, *"Otimizador Inteligente"*, *"Composição de Ingredientes / Ficha Técnica"*, *"Segundo Almoço"*.
6. **R6 — Modo Noturno Universal (`dark:`) e Layout Sem Overflow Horizontal:**
   - Toda página, modal, badge, tabela e widget em `core/forms.py` novo ou editado DEVE declarar classes Tailwind para tema claro e escuro (ex: `bg-white dark:bg-slate-900`, `text-zinc-900 dark:text-slate-100`, `border-zinc-200 dark:border-slate-800`).
   - Testar visualmente/estruturalmente para não gerar barra de rolagem horizontal na página em desktop (`1280px+`).
7. **R7 — Ambiente Windows PowerShell 5.1:**
   - Sempre usar `.venv\Scripts\python.exe manage.py ...`.
   - **NUNCA** usar `&&` ou `||` (não suportados no PowerShell 5.1). Usar `; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }` ou `; if ($?) { ... }`.
   - **NUNCA** usar comandos POSIX (`grep`, `head`, `tail`, `rm -rf`). Usar `Select-String`, `Get-Content -Head/-Tail`, `Remove-Item`.
8. **R8 — Portabilidade SQLite (Dev/Tests) + PostgreSQL (Render Produção):**
   - Não escrever SQL cru específico de SQLite ou Postgres. Usar ORM Django.
   - Ter em mente que `select_for_update()` é no-op em SQLite mas bloqueia linhas em PostgreSQL; sempre ordenar locks determinísticos (ex: `Insumo` antes de `LoteInsumo`, ordenação por `id` crescente) para evitar deadlocks em produção.
9. **R9 — Armadilha de `Estudante.save()` em Operações em Lote (`core/models.py:188-198`):**
   - `Estudante.save()` força automaticamente `permite_dois_almocos_por_janta = True` e `permite_duas_jantas_por_almoco = True` quando `categoria in (BOLSISTA, ALOJADO)`.
   - `Estudante.objects.bulk_create()` e `bulk_update()` **NÃO** executam `.save()`. Sempre atribuir essas duas flags manualmente antes do `bulk_create`/`bulk_update`.
10. **R10 — Isolamento Atômico e Zero Regressão:**
    - Nunca alterar arquivos de outro upgrade sem que faça parte das dependências declaradas.
    - Só considerar o upgrade concluído quando `check`, `makemigrations --check --dry-run` e **toda a suíte** (`test`) estiverem 100% verdes.

### 0.2. Fluxo Determinístico de 6 Passos para Cada Upgrade

1. **Ler Antes de Editar:** abra e leia integralmente os arquivos listados em `[MODIFY]` do `UPG-XX` escolhido (não confie em suposições).
2. **Checar Dependências:** verifique se os `UPG-*` listados em `Dependências` já estão commitados no `git log`.
3. **Implementar na Ordem Segura:** `constants.py` → `models.py` → `makemigrations` → `services/` → `forms.py` → `permissions.py`/`context_processors.py` → `views/` + `urls.py` → `templates/` + `static/js/`.
4. **Escrever Testes Automatizados:** adicione todos os casos exigidos na subseção **Testes Automatizados Obrigatórios** do `UPG-XX`.
5. **Executar Verificação em PowerShell 5.1:** rode os comandos exatos listados no `UPG-XX` + suíte completa.
6. **Auditar Diff e Commitar:** rode `git status --short` e `git diff --stat`; confirme zero sobras temporárias e faça o commit com a mensagem sugerida.

### 0.3. Template de Prompt Pronta para Executar um Upgrade

```text
Você vai executar SOMENTE o upgrade <ID_DO_UPGRADE> descrito em C:\Users\pedro\PycharmProjects\Bandex\docs\PLANO_UPGRADES_BANDEX.md.
Antes de editar qualquer arquivo:
1. Leia integralmente a Seção 0 (Regras Invioláveis R1–R10) e toda a especificação do <ID_DO_UPGRADE> em PLANO_UPGRADES_BANDEX.md.
2. Leia todos os arquivos listados em [MODIFY] do <ID_DO_UPGRADE>.
3. Siga exatamente os passos especificados, respeitando o ambiente Windows PowerShell 5.1 (.venv\Scripts\python.exe, sem usar &&).
4. Implemente todos os testes obrigatórios do <ID_DO_UPGRADE>.
5. Execute python manage.py check, makemigrations --check --dry-run e a suíte completa python manage.py test.
6. Só responda após 100% dos testes passarem e faça um commit único com a mensagem sugerida no upgrade.
```

---

## Seção 1 — Roadmap Master (18 Upgrades em 4 Ondas)

### 1.1. Matriz Priorizada de Execução

| ID | Título do Upgrade | Onda | Prioridade | Esforço | Migration? | Dependências | Commit Sugerido |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| **UPG-01** | Saneamento de Produção, Bugs Críticos de Infra e `README.md` | 1 | P0 | P | Não | Nenhuma | `fix(infra): corrige email settings, fontes Linux, signal de turnos e healthz` |
| **UPG-02** | Fundação de UI: `[x-cloak]`, Tema na Navbar, `_pagination.html` e Dark Mode | 1 | P0 | M | Não | Nenhuma | `feat(ui): centraliza tema na navbar, adiciona [x-cloak] e paginação universal` |
| **UPG-03** | Design System de Feedback (`bandex_ui.js`): Eliminar 33 `alert()`/`confirm()` | 1 | P0 | M | Não | `UPG-02` | `feat(ui): substitui diálogos nativos por toasts e modal acessível em bandex_ui.js` |
| **UPG-04** | Correção de Bugs de Lógica em Cardápios & Otimizador MILP | 1 | P0 | P | Não | `UPG-03` | `fix(cardapios): corrige edição/exclusão de cardápios e agregação Avg no otimizador` |
| **UPG-05** | Portal Público do Cardápio Semanal para Estudantes (`/cardapio/`) | 2 | P1 | P | Não | `UPG-01`, `UPG-02` | `feat(publico): cria página pública e API cacheada do cardápio semanal` |
| **UPG-06** | Portaria / Catraca 2.0: Sync Ao Vivo, Debounce, Estorno Imutável, Áudio e Atalhos | 2 | P1 | G | Sim (`EstornoAcesso`) | `UPG-02`, `UPG-03` | `feat(portaria): adiciona sync de turno, debounce 3s, estorno imutável e atalhos` |
| **UPG-07** | Central de Créditos 2.0: Estorno Auditável, Extrato, Recibo 80mm e Fechamento | 2 | P1 | G | Sim (`TransacaoFinanceira`) | `UPG-02`, `UPG-03` | `feat(central): adiciona estorno auditável, extrato, recibo térmico e fechamento` |
| **UPG-08** | Gestão em Lote de Estudantes: Importação CSV/XLSX e Ações Semestrais | 2 | P1 | M | Não | `UPG-02`, `UPG-03` | `feat(central): adiciona importação CSV/XLSX em 2 etapas e ações em lote de alunos` |
| **UPG-09** | Cardápios 2.0: Grade Semanal, Clonar Semana, Ficha Técnica BOM e Calendário Web | 2 | P1 | G | Não | `UPG-03`, `UPG-04` | `feat(cardapios): adiciona grade semanal, clonagem, editor BOM e calendário acadêmico` |
| **UPG-10** | Reestruturação & Saneamento Sanitário do Estoque (`10A` → `10D`) | 2 | P0/P1 | GG | Sim (`10C`) | `UPG-02`, `UPG-03`, `UPG-04` | `feat(estoque): reestrutura cockpit, saneamento sanitário, lotes, ledger e compras` |
| **UPG-11** | Performance SQL, Batch ML Forecasting, `CACHES` e 9 Blocos de Índices | 3 | P1 | G | Sim (Índices) | `UPG-06`, `UPG-07`, `UPG-10` | `perf(db): adiciona batch ML forecasting, camada de cache e índices compostos` |
| **UPG-12** | Analytics Executivo, Painel de Saúde da IA, Portal Inteligente e Dossiê PDF | 3 | P2 | G | Não | `UPG-02`, `UPG-07`, `UPG-11` | `feat(analytics): turbina portal, dashboard live com curvas, saúde da IA e PDF` |
| **UPG-13** | Governança Institucional: Tarifas Configuráveis e `AuditEvent` Imutável | 3 | P2 | M | Sim (`Config`, `AuditEvent`) | `UPG-01`, `UPG-11` | `feat(governanca): adiciona tarifas dinâmicas e trilha imutável AuditEvent` |
| **UPG-14** | Tailwind CSS Compilado Local, Vendor JS Local e CSP Estrito Django 6.1 | 4 | P1 | GG | Não | `UPG-02`..`UPG-13` (templates estabilizados) | `build(csp): compila Tailwind CSS local, internaliza Alpine CSP e ativa CSP` |
| **UPG-15** | Acessibilidade Completa (WCAG AA) e Polimento Mobile / Skeletons | 4 | P2 | G | Não | `UPG-02`, `UPG-03`, `UPG-14` | `feat(a11y): associa 69 labels, adiciona ARIA em modais, alt, live regions e skeletons` |
| **UPG-16** | Observabilidade (`LOGGING`), Throttle em `/login/` e Storage S3/R2 + Mídia Protegida | 4 | P1 | M | Não | `UPG-01`, `UPG-11` | `security(ops): configura LOGGING stdout, rate-limit no login e storage S3/R2` |
| **UPG-17** | Esteira CI/CD GitHub Actions (SQLite + PostgreSQL + Docker) e Cron Jobs | 4 | P2 | P | Não | `UPG-10A`, `UPG-16` | `ci(github): cria workflow CI com SQLite, Postgres 16 e build Docker` |
| **UPG-18** | Refatoração Estrutural: Pacote `core/views/admin/` e Templatetags `bandex_ui` | 4 | P3 | M | Não | `UPG-09`, `UPG-12`, `UPG-13` | `refactor(views): modulariza admin_views em pacote e cria templatetags bandex_ui` |

*Legenda de Esforço: **P** = Pequeno (1–3h), **M** = Médio (3–6h), **G** = Grande (6–12h), **GG** = Épico subdividido em commits atômicos.*

### 1.2. Grafo de Dependências

```mermaid
flowchart LR
    U1[UPG-01 Infra/Fixes] --> U5[UPG-05 Cardápio Público]
    U1 --> U13[UPG-13 Tarifas/Audit]
    U1 --> U16[UPG-16 Logging/S3/Throttle]
    U2[UPG-02 UI/Tema/Paginação] --> U3[UPG-03 BandexUI Toast/Confirm]
    U2 --> U5
    U3 --> U4[UPG-04 Fixes Cardápio/MILP]
    U3 --> U6[UPG-06 Portaria 2.0]
    U3 --> U7[UPG-07 Central 2.0]
    U3 --> U8[UPG-08 Import Lote Alunos]
    U4 --> U9[UPG-09 Cardápios 2.0/BOM]
    U4 --> U10[UPG-10 Estoque 10A-10D]
    U6 --> U11[UPG-11 Perf/Cache/Índices]
    U7 --> U11
    U10 --> U11
    U11 --> U12[UPG-12 Analytics/IA/Portal]
    U11 --> U13
    U11 --> U16
    U16 --> U17[UPG-17 CI/CD + Crons]
    U9 --> U14[UPG-14 Tailwind/CSP]
    U12 --> U14
    U13 --> U14
    U14 --> U15[UPG-15 A11y/Mobile]
    U12 --> U18[UPG-18 Refactor admin_views]
    U13 --> U18
```

---

## Seção 2 — Especificação Cirúrgica dos Upgrades

---

## Onda 1 — Fundação & Bugs Críticos

### UPG-01 — Saneamento de Produção, Bugs Críticos de Infra e Atualização do `README.md`

- **Onda:** 1 | **Prioridade:** P0 | **Impacto:** Alto | **Esforço:** P | **Dependências:** Nenhuma | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
1. **`MAILERS` inválido em `bandex/settings.py:191-207`:** configura um dicionário `MAILERS = {'default': ...}` que não existe no Django 6.1 (`global_settings` só reconhece `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`). Qualquer envio de e-mail ignora as variáveis `DJANGO_EMAIL_*`.
2. **Fonte Linux quebrada no Instagram (`core/services/instagram_menu_service.py:47-59` e `141-147`):** `Dockerfile:10` instala `fonts-dejavu-core`, mas `gerar_imagem_cardapio_dia()` pede `"segoeuib.ttf"` e `"segoeui.ttf"` (Windows-only). No Linux/Render, `_obter_fonte()` falha em todos os caminhos e cai em `ImageFont.load_default()` (fonte bitmap minúscula ilegível!).
3. **Dependências mortas em `requirements.txt:8,10`:** `joblib>=1.4.0` e `pulp>=4.2.0` têm **0 imports** no projeto inteiro (`lightgbm` nativo substituiu `joblib` e `scipy.optimize.milp` substituiu `pulp`). `pulp` puxa 6 pacotes extras desnecessários no container Render (incluindo `pydantic`, `pydantic-core`, `orloge`, `cpsat-logutils`).
4. **Bug no Signal de Turnos (`core/signals.py:16-66`):** quando `ConfiguracaoOperacional.save()` roda sem fechamento explícito de turno (ex.: ativar `bloqueio_emergencia` às 08:00 da manhã), o fallback das linhas 63–66 percorre todos os turnos fechados e chama `ConsumoAnalyticsService.consolidar_turno(hoje, turno)` para Almoço e Jantar que ainda nem aconteceram, sobrescrevendo o Data Mart com `0` check-ins.
5. **Healthcheck raso (`bandex/urls.py:15-16`):** `healthz()` apenas devolve `{"status": "ok"}` sem verificar se o banco responde quando solicitado (`?db=1` ou `/readyz/`).
6. **`README.md` desatualizado (`README.md:1-179`):** ainda cita "121 testes", `joblib`, `pulp`, credenciais fixas `admin123`/`operador123`/`caixa123`, `ALLOWED_HOSTS=*`, e não documenta o deploy no Render (`Dockerfile`, `render.yaml`, `bootstrap_admin`, `DJANGO_SECRET_KEY >= 32` chars).

#### 2. Mapa de Arquivos
- `[MODIFY] bandex/settings.py`
- `[MODIFY] bandex/urls.py`
- `[MODIFY] core/services/instagram_menu_service.py`
- `[MODIFY] core/signals.py`
- `[MODIFY] requirements.txt`
- `[MODIFY] README.md`
- `[MODIFY] core/tests/test_deploy_render.py`

#### 3. Especificação Técnica Passo a Passo
1. **Corrigir configurações de E-mail (`bandex/settings.py:191-207`):**
   Substituir o bloco `MAILERS = ...` por settings padrão do Django:
   ```python
   if not DEBUG and not TESTING:
       EMAIL_BACKEND = os.environ.get('DJANGO_EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
       EMAIL_HOST = os.environ.get('DJANGO_EMAIL_HOST', 'localhost')
       EMAIL_PORT = int(os.environ.get('DJANGO_EMAIL_PORT', '587'))
       EMAIL_USE_TLS = os.environ.get('DJANGO_EMAIL_USE_TLS', 'True').lower() in ('true', '1', 'yes')
       EMAIL_HOST_USER = os.environ.get('DJANGO_EMAIL_HOST_USER', '')
       EMAIL_HOST_PASSWORD = os.environ.get('DJANGO_EMAIL_HOST_PASSWORD', '')
   else:
       EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
   DEFAULT_FROM_EMAIL = os.environ.get('DJANGO_DEFAULT_FROM_EMAIL', 'bandex@localhost')
   ```
2. **Corrigir fallback de fontes Linux (`core/services/instagram_menu_service.py:47-59` e `141-147`):**
   - Alterar `_obter_fonte(cls, nomes_arquivo: Union[str, Sequence[str]], tamanho: int) -> ImageFont.FreeTypeFont` para aceitar string ou tupla/lista de candidatos.
   - Iterar sobre cada `nome` em `nomes_arquivo` testando: `C:\Windows\Fonts\<nome>`, `/usr/share/fonts/truetype/dejavu/<nome>`, `/usr/share/fonts/truetype/liberation/<nome>`, e `<nome>`.
   - Criar constantes de classe `FONTE_BOLD = ("segoeuib.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf")` e `FONTE_REGULAR = ("segoeui.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf")` e usá-las nas linhas 141–147.
3. **Limpar `requirements.txt:8,10`:**
   - Remover `joblib>=1.4.0` e `pulp>=4.2.0` após confirmar com `Select-String` que não há imports em `core/` nem `bandex/`.
4. **Corrigir `core/signals.py:16-66`:**
   - Incluir `"bloqueio_emergencia"` em `values(...)` dentro de `capturar_estado_anterior_turnos` (linha 23).
   - Em `consolidar_turnos_ao_fechar_operacao`: remover o loop cego das linhas 63–66. Só consolidar quando `anterior is not None` para `turnos_fechados_agora` (onde `anterior.get(campo) is True` e `getattr(instance, campo) is False`). Caso `bloqueio_emergencia` mude de `False -> True`, consolidar **apenas** um turno que estivesse aberto naquele instante (`anterior.get(campo) is True`).
5. **Adicionar probe opcional de BD em `bandex/urls.py:15-16` e `bandex/settings.py:246`:**
   - Manter `GET /healthz/` retornando `200 {"status": "ok"}` rápido para liveness do Render.
   - Adicionar `GET /readyz/` (ou `?db=1` em `/healthz/`) executando `connection.ensure_connection()` + `SELECT 1`; em sucesso retorna `200 {"status": "ok", "database": "ok"}`, em erro retorna `503 {"status": "error", "database": "unavailable"}` (sem expor detalhes da exceção).
   - Atualizar `SECURE_REDIRECT_EXEMPT = [r'^healthz/$', r'^readyz/$']` em `bandex/settings.py:246`.
6. **Atualizar `README.md`:**
   - Atualizar badge/texto de testes (`141+`), substituir `joblib`/`pulp` por `LightGBM (.txt + SHA-256)` e `SciPy HiGHS`, remover seção que lista senhas fixas `admin123`/`operador123`/`caixa123` (documentar `python manage.py bootstrap_admin` e variáveis `DJANGO_SEED_*`), corrigir `DJANGO_ALLOWED_HOSTS` (obrigatório em produção sem `*`), e documentar seção de deploy no Render (`Dockerfile`, `render.yaml`, `DJANGO_SECRET_KEY >= 32` chars).

#### 4. Armadilhas Conhecidas (Pitfalls)
- Não remover o fallback `ImageFont.load_default()` no final de `_obter_fonte`, apenas colocá-lo como último recurso depois de testar as fontes DejaVu.
- Ao remover `joblib` e `pulp` de `requirements.txt`, manter `scikit-learn` porque `treinar_modelo_demanda.py` usa `TimeSeriesSplit`, `mean_absolute_error` e `mean_absolute_percentage_error`.
- Manter `/healthz/` sem consulta ao banco por padrão para não atrasar o boot check do Render enquanto migrations ou pool inicializam; deixar a checagem de banco em `/readyz/` e `/healthz/?db=1`.

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_deploy_render.py`)
- `test_email_settings_usados_no_lugar_de_mailers`: verifica `not hasattr(settings, "MAILERS")` e presença de `EMAIL_BACKEND`.
- `test_readyz_retorna_200_e_503_em_falha_db`: GET `/readyz/` -> 200; mockando falha no cursor -> 503 sem vazar traceback.
- `test_signal_bloqueio_emergencia_nao_sobrescreve_turnos_futuros`: com café/almoço/jantar fechados, alternar `bloqueio_emergencia=True` e `save()` NÃO deve criar `MetricaConsumoRefeicao` zerada para almoço/jantar.
- `test_instagram_obter_fonte_aceita_tupla_fallback_dejavu`: valida que `_obter_fonte(("fonte_inexistente_xyz.ttf", "DejaVuSans.ttf"), 20)` resolve sem erro.

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py check; if ($?) { .venv\Scripts\python.exe manage.py test core.tests.test_deploy_render core.tests.test_instagram_generator core.tests.test_security_audit --verbosity=2 }
```
Depois rodar suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `fix(infra): corrige email settings, fontes Linux, signal de turnos e healthz`

---

### UPG-02 — Fundação de UI Global: `[x-cloak]`, Tema Universal na Navbar, Paginação Reutilizável (`_pagination.html`) e Correções de Dark Mode/Nav

- **Onda:** 1 | **Prioridade:** P0 | **Impacto:** Alto | **Esforço:** M | **Dependências:** Nenhuma | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
1. **FOUC por ausência de `[x-cloak]`:** `x-cloak` é usado em `templates/central/index.html:29,46,117,121,133,310` e `templates/estoque/inventario_list.html:95`, mas `templates/base.html:34-37` não define `[x-cloak] { display: none !important; }`.
2. **Botão de Modo Escuro duplicado 13 vezes e ausente em 20 telas:** `alternarTemaAdmin()` é copiado em 13 templates (`analise_alunos.html:15-22`, `cardapios_list.html:18-25`, `cardapio_cadastrar.html:22-29`, `compras_suprimentos.html:25-32`, `dashboard_live.html:26-33`, `dossie_aluno.html:12-19`, `funcionarios_list.html:15-22`, `funcionario_form.html:19-26`, `instagram_generator.html:28-35`, `otimizador_cardapio_ia.html:25-32`, `pontos_list.html:15-22`, `ponto_form.html:19-26`, `super_log.html:15-22`), enquanto `portal.html`, `central/*`, `portaria/*`, `estoque/*` e `cardapios/componente_form.html` ficam sem alternador visível.
3. **Navbar sem estado ativo e esmagada no mobile (`templates/base.html:60-90`):** nenhum link destaca o módulo atual e em telas `< 768px` usa scroll horizontal em linha única.
4. **Falhas graves de paginação:**
   - `CentralCreditosHubView` (`core/views/central_views.py:26`, `paginate_by = 25`) e `AnaliseAlunosListView` (`core/views/admin_views.py:600`, `paginate_by = 30`) paginam no backend, mas `templates/central/index.html` e `templates/administracao/analise_alunos.html` **não renderizam botões de página** (página 2+ inacessível!).
   - `templates/administracao/super_log.html:150,158` constrói `?page={{ ... }}&{{ filtros.urlencode }}` onde `filtros = self.request.GET` (`admin_views.py:672`), acumulando `?page=3&page=2&...` na URL!
   - `CardapioListCreateView` (`admin_views.py:181`) corta silenciosamente em `[:40]` e `FuncionarioListView` (`admin_views.py:724`) não pagina nem filtra.
5. **Restos sem `dark:`:** `core/forms.py:231-262` (`EstudanteForm`), `templates/central/form_estudante.html:174` (`#btn-retake`), `templates/estoque/inventario_list.html:126`, `templates/estoque/inventario_contagem.html:50`, `templates/estoque/requisicao_detail.html:82`, `templates/estoque/dashboard.html:122` e `templates/estoque/requisicoes_list.html:79` (botões `bg-zinc-900` invisíveis sobre `dark:bg-slate-900`).
6. **Mensagens Django sem botão de fechar (`templates/base.html:117-129`).**

#### 2. Mapa de Arquivos
- `[NEW] templates/partials/_pagination.html`
- `[NEW] core/tests/test_ui_standards.py`
- `[MODIFY] templates/base.html`
- `[MODIFY] static/js/theme_toggle.js`
- `[MODIFY] templates/administracao/analise_alunos.html`
- `[MODIFY] templates/administracao/cardapios_list.html`
- `[MODIFY] templates/administracao/cardapio_cadastrar.html`
- `[MODIFY] templates/administracao/compras_suprimentos.html`
- `[MODIFY] templates/administracao/dashboard_live.html`
- `[MODIFY] templates/administracao/dossie_aluno.html`
- `[MODIFY] templates/administracao/funcionarios_list.html`
- `[MODIFY] templates/administracao/funcionario_form.html`
- `[MODIFY] templates/administracao/instagram_generator.html`
- `[MODIFY] templates/administracao/otimizador_cardapio_ia.html`
- `[MODIFY] templates/administracao/pontos_list.html`
- `[MODIFY] templates/administracao/ponto_form.html`
- `[MODIFY] templates/administracao/super_log.html`
- `[MODIFY] templates/central/index.html`
- `[MODIFY] templates/central/form_estudante.html`
- `[MODIFY] core/forms.py`
- `[MODIFY] core/views/admin_views.py`
- `[MODIFY] templates/estoque/inventario_list.html`
- `[MODIFY] templates/estoque/inventario_contagem.html`
- `[MODIFY] templates/estoque/requisicao_detail.html`
- `[MODIFY] templates/estoque/dashboard.html`
- `[MODIFY] templates/estoque/requisicoes_list.html`

#### 3. Especificação Técnica Passo a Passo
1. **`templates/base.html`:**
   - Adicionar `[x-cloak] { display: none !important; }` no `<style>` do `<head>`.
   - Adicionar `<nav aria-label="Navegação principal">` com destaque ativo via `request.path`:
     - `/portaria/` -> `pode_catraca`
     - `/central/` -> `pode_central`
     - `/cardapios/` -> `pode_cardapios`
     - `/estoque/` -> `pode_estoque`
     - `/administracao/` -> `pode_admin`
   - Adicionar botão único de tema na navbar (`data-theme-toggle`, `aria-label="Alternar tema claro/escuro"`) ao lado do perfil/Sair, e menu drawer mobile (`md:hidden`) em Alpine para telas pequenas.
   - Tornar os avisos `{% if messages %}` (`L117-129`) dispensáveis (`x-data="{ open: true }"`, `x-show="open"`, `role="alert"`, botão `✕` com `aria-label="Fechar aviso"`).
2. **`static/js/theme_toggle.js` e remoção dos 13 duplicados:**
   - Expor `window.BandexTheme = { toggle(), get(), apply() }`, atualizar `aria-pressed` no(s) botão(ões) `[data-theme-toggle]` e ligar listener via `DOMContentLoaded`; manter `window.alternarTemaAdmin = window.BandexTheme.toggle` por compatibilidade.
   - Remover os 13 botões `<button ... onclick="alternarTemaAdmin()">` das linhas exatas listadas no diagnóstico acima.
3. **Criar `templates/partials/_pagination.html`:**
   - Usar tag nativa do Django 6.1 `{% querystring page=page_obj.previous_page_number %}` e `{% querystring page=page_obj.next_page_number %}` e `{% querystring page=num %}` para preservar filtros ativos sem nunca duplicar `page=`.
   - Renderizar apenas quando `page_obj.paginator.num_pages > 1` (exibindo resumo `Exibindo {{ page_obj.start_index }}–{{ page_obj.end_index }} de {{ page_obj.paginator.count }}` mesmo com 1 página, opcionalmente via parâmetro).
   - Usar `<nav aria-label="Paginação">`, `aria-current="page"` na página ativa e suporte completo `dark:`.
4. **Ligar paginação nas views e templates:**
   - `super_log.html:147-163`: substituir bloco manual pelo `{% include "partials/_pagination.html" %}`.
   - `central/index.html` e `analise_alunos.html`: incluir `{% include "partials/_pagination.html" %}` abaixo da listagem (`paginate_by` já está configurado nas duas views!).
   - `FuncionarioListView` (`core/views/admin_views.py:724`): adicionar `paginate_by = 25` e filtro `q` (nome/username) + `{% include "partials/_pagination.html" %}` e campo de busca em `funcionarios_list.html`.
   - `CardapioListCreateView` (`core/views/admin_views.py:181`): remover `[:40]`, adicionar filtros `data_inicio`, `data_fim`, `tipo_refeicao`, paginar com `Paginator(..., 18)` passando `page_obj`, e incluir `_pagination.html` em `cardapios_list.html`.
5. **Corrigir classes `dark:`:**
   - `EstudanteForm` (`core/forms.py:231-262`): adicionar `dark:bg-slate-900 dark:border-slate-700 dark:text-white dark:focus:border-emerald-500` em `matricula`, `nome_completo`, `pronome`, `categoria`, `status_elegibilidade`, `motivo_inelegibilidade` e checkboxes.
   - Corrigir `form_estudante.html:174`, `inventario_list.html:126`, `inventario_contagem.html:50`, `requisicao_detail.html:82`, `estoque/dashboard.html:122`, `requisicoes_list.html:79`.

#### 4. Armadilhas Conhecidas (Pitfalls)
- Em `central/index.html`, lembre-se da busca incremental Alpine (`x-for`): ao estar sem filtro de busca ou após limpar, os links de página de `_pagination.html` recarregam a tabela paginada do servidor mantendo `?q=...`.
- Verifique `core/tests/test_views.py` e `test_fase6_suite.py` para garantir que nenhum teste espere mais de 18 cardápios na página 1 de `/cardapios/` sem paginação (se existir, ajustar `?page=` ou verificar).
- Não remova `theme_toggle.js` de `<head>` em `base.html`, pois ele aplica a classe `dark` antes da pintura inicial evitando flash claro.

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_ui_standards.py`)
- `test_x_cloak_css_presente_no_base_html`: verifica `[x-cloak]` em `GET /` (ou `login`).
- `test_nenhum_template_duplica_alternar_tema_admin`: garante 0 ocorrências de `alternarTemaAdmin` fora de `base.html`/`theme_toggle.js`.
- `test_paginacao_super_log_nao_duplica_parametro_page`: criar >= 55 logs, acessar `/administracao/super-log/?page=2&liberado=true`, verificar que o link de página 3 contém `page=3` uma única vez e preserva `liberado=true`.
- `test_central_e_analise_alunos_renderizam_paginacao`: criar 31+ estudantes e verificar links de paginação em `/central/` e `/administracao/alunos/`.

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py check; if ($?) { .venv\Scripts\python.exe manage.py test core.tests.test_ui_standards core.tests.test_views --verbosity=2 }
```
Depois rodar suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(ui): centraliza tema na navbar, adiciona [x-cloak] e paginação universal`

---

### UPG-03 — Design System de Feedback (`bandex_ui.js`): Eliminar Todos os 33 `alert()`/`confirm()` Nativos + Consolidação de `BandexUtils`

- **Onda:** 1 | **Prioridade:** P0 | **Impacto:** Alto | **Esforço:** M | **Dependências:** `UPG-02` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
Foram encontradas **33 chamadas nativas bloqueantes** (`29 alert()` e `4 confirm()`) em 9 arquivos:

| Arquivo | Linha(s) | Tipo | Contexto |
| :--- | :--- | :---: | :--- |
| `templates/administracao/cardapio_cadastrar.html` | `1011, 1022, 1056, 1059, 1078, 1081, 1170, 1173` | `alert` (8) | Validação e erros ao salvar/desativar modelo ou criar item rápido |
| `templates/administracao/cardapio_cadastrar.html` | `1064` | `confirm` (1) | Desativar refeição pré-programada |
| `templates/administracao/compras_suprimentos.html` | `356, 364, 558, 562` | `alert` (4) | Erros de cálculo/rede e erro ao salvar estoque inline (sucesso L555 é silencioso!) |
| `templates/administracao/dashboard_live.html` | `280, 283` | `alert` (2) | Erro de API/rede ao alternar turno |
| `templates/administracao/instagram_generator.html` | `327` | `confirm` (1) | Popular semana inteira no banco |
| `templates/administracao/instagram_generator.html` | `346, 349` | `alert` (2) | Erro ao popular semana |
| `templates/administracao/otimizador_cardapio_ia.html` | `449, 478, 488, 747, 775, 778, 782` | `alert` (7) | Validação de turno, erro MILP/rede, sucesso/erro ao aprovar grade |
| `templates/administracao/otimizador_cardapio_ia.html` | `753` | `confirm` (1) | Aprovar e gravar N cardápios no banco |
| `templates/central/form_estudante.html` | `197, 202, 234` | `alert` (3) | Tipo de imagem inválido, >5MB, erro de decodificação |
| `templates/estoque/entrada_nf.html` | `237` | `alert` (1) | Validação de NF sem itens |
| `templates/estoque/inventario_contagem.html` | `140` | `confirm` (1) | Inline `onclick="return confirm(...)"` ao aprovar inventário |
| `static/js/webcam_capture.js` | `48, 85` | `alert` (2) | `getUserMedia` indisponível ou permissão/câmera recusada |

Além disso:
- Ações destrutivas sem confirmação: `dashboard_live.html:62` (*Fechar Todas*), `dashboard_live.html:68` (*Bloqueio Total*) e `pontos_list.html:81-86` (*Desativar catraca ativa*).
- Código duplicado em JS: `_fallbackEsc` / `_escMap` repetido **5 vezes** (`gate_operator.js:142-150`, `gate_monitor.js:173-181`, `compras_suprimentos.html:372-373` e `415-416`, `otimizador_cardapio_ia.html:512-513`), `getCsrfToken()` repetido em `cardapio_cadastrar.html:873-879`, `_formatarDataLocalISO()` duplicado em `compras_suprimentos.html:303-324` e `otimizador_cardapio_ia.html:403-423`, e `BandexUtils.postJson()` (`bandex_utils.js:86-96`) tem **0 usos**.

#### 2. Mapa de Arquivos
- `[NEW] static/js/bandex_ui.js`
- `[NEW] templates/partials/_ui_feedback.html`
- `[MODIFY] templates/base.html`
- `[MODIFY] static/js/bandex_utils.js`
- `[MODIFY] static/js/webcam_capture.js`
- `[MODIFY] static/js/gate_operator.js`
- `[MODIFY] static/js/gate_monitor.js`
- `[MODIFY] templates/administracao/cardapio_cadastrar.html`
- `[MODIFY] templates/administracao/compras_suprimentos.html`
- `[MODIFY] templates/administracao/dashboard_live.html`
- `[MODIFY] templates/administracao/instagram_generator.html`
- `[MODIFY] templates/administracao/otimizador_cardapio_ia.html`
- `[MODIFY] templates/administracao/pontos_list.html`
- `[MODIFY] templates/central/form_estudante.html`
- `[MODIFY] templates/estoque/entrada_nf.html`
- `[MODIFY] templates/estoque/inventario_contagem.html`
- `[MODIFY] core/tests/test_ui_standards.py`

#### 3. Especificação Técnica Passo a Passo
1. **Criar `static/js/bandex_ui.js` + `templates/partials/_ui_feedback.html`:**
   - Registrar store Alpine `Alpine.store('ui', ...)` e alias global `window.BandexUI`:
     - `toast(message, type = 'info', duration = 4500)`: adiciona toast empilhável com `success|error|warning|info`, barra de tempo, pausa no hover, botão fechar (`aria-label="Fechar notificação"`), `role="status"` (`role="alert"` quando `error`).
     - `confirm({ title, message, confirmLabel = 'Confirmar', cancelLabel = 'Cancelar', variant = 'primary' })`: retorna `Promise<boolean>`. Renderiza modal em `_ui_feedback.html` com `role="alertdialog"`, `aria-modal="true"`, `aria-labelledby`, `aria-describedby`, fechamento por `Escape` (resolve `false`), foco automático no botão seguro, e restauração de foco ao fechar.
   - Incluir `<script src="{% static 'js/bandex_ui.js' %}"></script>` em `templates/base.html` logo após `bandex_utils.js`, e `{% include "partials/_ui_feedback.html" %}` antes de `{% block extra_scripts %}`.
2. **Substituir todas as 33 ocorrências de `alert()`/`confirm()`:**
   - Em `compras_suprimentos.html:555`, adicionar também `BandexUI.toast("Estoque atualizado.", "success")` quando a edição inline salvar com sucesso.
   - Em `inventario_contagem.html:140`, trocar `onclick="return confirm(...)"` por listener que abre `await BandexUI.confirm({ title: "Aprovar Inventário?", ... variant: "danger" })` antes de submeter o form.
   - Em `otimizador_cardapio_ia.html:775`, exibir `BandexUI.toast(..., "success")` e redirecionar após ~800ms (ou usar redirecionamento normal).
   - Em `webcam_capture.js:48,85`, usar `window.BandexUI?.toast(...)` (com fallback seguro para elemento inline de status caso usado fora do `base.html`).
3. **Proteger ações críticas sem confirmação:**
   - `dashboard_live.html:62` (*Fechar Todas*) e `68` (*Bloqueio Total* -> `variant: 'danger'`).
   - `pontos_list.html:81-86`: interceptar submit quando o ponto está ativo pedindo confirmação via `BandexUI.confirm`.
4. **Consolidar `static/js/bandex_utils.js`:**
   - Adicionar `BandexUtils.requestJson(url, { method = 'GET', payload = null, signal = null } = {})`: verifica `resp.ok`, tenta parsear JSON com segurança (sem quebrar se servidor devolver HTML 500/403), extrai `data.error || data.mensagem || "Erro HTTP " + resp.status` em erro tipado.
   - Adicionar `BandexUtils.formatLocalISO(date)` e `BandexUtils.addDays(date, days)`.
   - Deletar os 5 blocos duplicados de `_fallbackEsc`/`_escMap` (`gate_operator.js:142-150`, `gate_monitor.js:173-181`, `compras_suprimentos.html:372-373, 415-416`, `otimizador_cardapio_ia.html:512-513`), `getCsrfToken()` em `cardapio_cadastrar.html:873-879`, e `_formatarDataLocalISO` duplicado em `compras_suprimentos.html` e `otimizador_cardapio_ia.html`.

#### 4. Armadilhas Conhecidas (Pitfalls)
- **`monitor_estudante.html` NÃO estende `base.html`:** `gate_monitor.js` roda isolado no visor do estudante! Por isso `monitor_estudante.html` carrega `bandex_utils.js` diretamente (`L72`), onde `BandexUtils.escapeHtml` existe. Nunca esperar `BandexUI` (ou Alpine) dentro de `monitor_estudante.html`.
- `BandexUI.confirm` retorna uma `Promise`, logo funções chamadoras devem virar `async` (`async function ...`). Em botões de submit síncrono (`inventario_contagem.html`, `pontos_list.html`), fazer `event.preventDefault()`, aguardar `await BandexUI.confirm(...)` e então chamar `form.submit()` (lembrando de enviar o `name="acao"` / valor do botão via hidden input se necessário!).

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_ui_standards.py`)
- `test_zero_alert_confirm_prompt_nativos`: ler todos os `.html` em `templates/` e `.js` em `static/js/` (exceto strings comentadas/literais documentais) e garantir **0 matches** de `\b(window\.)?(alert|prompt)\(` e nenhum `confirm\(` sem prefixo `BandexUI.` ou `.ui.`.
- `test_zero_esc_map_duplicado_nos_templates_e_js`: garantir que `_fallbackEsc` e `_escMap` não existem mais fora de `bandex_utils.js`.

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py test core.tests.test_ui_standards core.tests.test_security_audit --verbosity=2
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(ui): substitui diálogos nativos por toasts e modal acessível em bandex_ui.js`

---

### UPG-04 — Correção de Bugs de Lógica em Cardápios & Otimizador MILP

- **Onda:** 1 | **Prioridade:** P0 | **Impacto:** Alto | **Esforço:** P | **Dependências:** `UPG-03` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
1. **Edição de `CardapioRefeicao` ignora `pk` (`core/views/admin_views.py:290-343` + `core/services/menu_service.py:102-154`):** a rota `cardapios/<int:pk>/editar/` entrega `pk` para `CardapioCadastrarView.post(self, request, pk=None)`, porém o método não repassa `pk` a `MenuService.salvar_ou_atualizar_cardapio()`. Se o usuário editar a data ou o turno de um cardápio existente, `get_or_create(data_refeicao, tipo_refeicao)` cria um cardápio duplicado (ou sobrescreve silenciosamente outro dia!). Além disso, toda edição incrementa `+1` em `ComponenteCardapio.vezes_utilizado` para todos os itens (`menu_service.py:149-152`), distorcendo o score do otimizador IA.
2. **Sem exclusão de cardápio futuro (`core/urls.py:32-40`):** impossível excluir um cardápio lançado na data errada; `LogAcessoBandejao.cardapio` e `RequisicaoProducao.cardapio` usam `on_delete=models.PROTECT` (`core/models.py:1144`), podendo causar `ProtectedError` (500) se excluído sem validação.
3. **Agregação quebrada no `MenuOptimizationSolver` (`core/services/menu_optimization_service.py:168-173` e `207-208`):** usa `.values_list("categoria_proteina_principal").annotate(avg_checkins=F("total_checkins"))[:100]` (`F()` em vez de `Avg()` não agrega por grupo e sobrescreve chaves do dict!) e nem usa o resultado corretamente nas linhas 207–208. Além disso, linhas `557-563` e `594` usam `componentes.index(obj)` O(N) dentro do loop da matriz MILP.
4. **Resumo de custo não recalcula ao trocar prato na grade IA (`templates/administracao/otimizador_cardapio_ia.html:704-717`):** `_recalcularResumoGrade()` recalcula calorias e mix proteico, mas esquece `media_custo_porcao` e `custo_total_estimado_p85`.
5. **Código morto e URLs legadas:** `CardapioRefeicaoForm` importado sem uso (`core/views/admin_views.py:19`; definição em `core/forms.py:306-360`), query morta `modelos_preprogramados` em `CardapioListCreateView` (`admin_views.py:186`), e links legados `core:admin_cardapio_*` em `instagram_generator.html:242,248,303,309` e `otimizador_cardapio_ia.html:33,776`.

#### 2. Mapa de Arquivos
- `[MODIFY] core/services/menu_service.py`
- `[MODIFY] core/views/admin_views.py`
- `[MODIFY] core/views/__init__.py`
- `[MODIFY] core/urls.py`
- `[MODIFY] core/forms.py`
- `[MODIFY] core/services/menu_optimization_service.py`
- `[MODIFY] templates/administracao/cardapios_list.html`
- `[MODIFY] templates/administracao/otimizador_cardapio_ia.html`
- `[MODIFY] templates/administracao/instagram_generator.html`
- `[MODIFY] core/tests/test_cardapio_refactor_fase2.py`
- `[MODIFY] core/tests/test_ia_fase4.py`

#### 3. Especificação Técnica Passo a Passo
1. **`MenuService.salvar_ou_atualizar_cardapio(..., cardapio_id: Optional[int] = None)` (`core/services/menu_service.py:52-154`):**
   - Se `cardapio_id` for passado: buscar `cardapio = CardapioRefeicao.objects.select_for_update().get(pk=cardapio_id)`. Verificar se existe outro registro com `(data_refeicao, tipo_refeicao)` e `exclude(pk=cardapio_id)`; em caso positivo, levantar `ValidationError("Já existe um cardápio cadastrado para esta data e turno.")`.
   - Capturar IDs dos componentes anteriores (`ids_anteriores`) antes de salvar. Atualizar `data_refeicao` e `tipo_refeicao` em `cardapio`.
   - Só incrementar `vezes_utilizado = F("vezes_utilizado") + 1` para `ids - ids_anteriores` (se criação nova, `ids_anteriores` é vazio e todos incrementam).
   - Em `CardapioCadastrarView.post(self, request, pk=None, *args, **kwargs)` (`admin_views.py:290-343`), passar `cardapio_id=pk`.
2. **Exclusão segura (`CardapioDeleteView` + `/cardapios/<int:pk>/excluir/`):**
   - Criar `CardapioDeleteView(PermissaoCardapiosMixin, View)` aceitando apenas `POST`.
   - Verificar `LogAcessoBandejao.objects.filter(cardapio=cardapio).exists()` e `RequisicaoProducao.objects.filter(cardapio=cardapio).exists()`. Se houver vínculo, redirecionar com `messages.error(request, "Não é possível excluir: há acessos na catraca ou requisições da cozinha vinculados a este cardápio.")`. Caso livre, `cardapio.delete()` + `messages.success(...)`.
   - Registrar rota `path("cardapios/<int:pk>/excluir/", views.CardapioDeleteView.as_view(), name="cardapio_excluir")` e botão discreto com `BandexUI.confirm` em `cardapios_list.html`.
3. **Corrigir `MenuOptimizationSolver` (`core/services/menu_optimization_service.py`):**
   - Importar `Avg` de `django.db.models`. Substituir linhas `168-173` por `.values("categoria_proteina_principal").annotate(avg_checkins=Avg("total_checkins"))`, calculando o fator normalizado `[0.85..1.15]` em relação à média global do turno e aplicando no score de aceitabilidade (linhas `207-208`).
   - Substituir `componentes.index(obj)` (`L557-563, 594`) por mapa pré-calculado `comp_to_idx = {comp.pk: i for i, comp in enumerate(componentes)}`.
4. **Atualizar `_recalcularResumoGrade()` em `otimizador_cardapio_ia.html:704-717`:** incluir cálculo de custo médio por porção e custo total estimado P85 ao trocar componente no modal.
5. **Limpeza:** remover `CardapioRefeicaoForm` de `admin_views.py:19` e de `core/forms.py:306-360` (já verificado: zero usos no repo); remover `modelos_preprogramados` de `CardapioListCreateView`; atualizar links `admin_cardapio_*` em `instagram_generator.html` e `otimizador_cardapio_ia.html` para `core:cardapios_hub` / `core:cardapio_novo` / `core:cardapio_editar`.

#### 4. Armadilhas Conhecidas (Pitfalls)
- Em `MenuService.salvar_ou_atualizar_cardapio`, faça `prefetch_related` ou capture os IDs M2M (`acompanhamentos`, `saladas`, `bebidas`, `sobremesas`, `proteina_principal`, `proteina_secundaria`, `opcao_vegana`, `guarnicao`, `bebida`, `fruta`) **antes** de chamar `.set(...)` nos M2M!
- Verifique `core/tests/` antes de remover qualquer alias de URL em `core/urls.py:61-69` (NÃO remova aliases de `urls.py` por compatibilidade de testes antigos — apenas troque os links dos templates!).

#### 5. Testes Automatizados Obrigatórios
- `test_editar_cardapio_muda_data_sem_duplicar_nem_inflar_vezes_utilizado` (em `test_cardapio_refactor_fase2.py`)
- `test_editar_cardapio_bloqueia_colisao_com_outro_cardapio`
- `test_excluir_cardapio_livre_e_bloqueio_quando_vinculado_a_requisicao_ou_log`
- `test_otimizador_agregacao_avg_aceitabilidade` (em `test_ia_fase4.py`)

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py test core.tests.test_cardapio_refactor_fase2 core.tests.test_menu_kcal core.tests.test_ia_fase4 --verbosity=2
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `fix(cardapios): corrige edição/exclusão de cardápios e agregação Avg no otimizador`

---

## Onda 2 — Funcionalidades de Produto & Operação

### UPG-05 — Portal Público do Cardápio Semanal para Estudantes (`/cardapio/` + API Cacheada)

- **Onda:** 2 | **Prioridade:** P1 | **Impacto:** Alto | **Esforço:** P | **Dependências:** `UPG-01`, `UPG-02` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
Todas as rotas de cardápio em `core/urls.py:32-39, 62-69` exigem `PermissaoCardapiosMixin` (acesso restrito a funcionários). Estudantes não têm página pública para consultar as refeições do dia/semana, opção vegana, calorias, ingredientes, tarifas nem se o RU está aberto ou fechado naquele momento — embora `CardapioRefeicao` e `ConfiguracaoOperacional` já contenham todos esses dados estruturados.

#### 2. Mapa de Arquivos
- `[NEW] core/views/public_views.py`
- `[NEW] templates/publico/cardapio_semana.html`
- `[NEW] core/tests/test_public_menu.py`
- `[MODIFY] core/views/__init__.py`
- `[MODIFY] core/urls.py`
- `[MODIFY] core/signals.py`
- `[MODIFY] templates/auth/login.html`
- `[MODIFY] templates/base.html`

#### 3. Especificação Técnica Passo a Passo
1. **Criar `core/views/public_views.py` (sem `LoginRequiredMixin`):**
   - `CardapioPublicoSemanaView(TemplateView)` em `GET /cardapio/` (`name="cardapio_publico"`):
     - Lê parâmetro opcional `?semana=YYYY-MM-DD`; se ausente ou inválido, usa `hoje`. Calcula a segunda-feira daquela semana (`data - timedelta(days=data.weekday())`).
     - **Segurança contra enumeração:** limitar consulta estritamente a `[hoje - 30 dias, hoje + 30 dias]`; datas fora dessa janela retornam à semana atual com aviso discreto.
     - Busca os 7 dias da semana (`segunda`..`domingo`) em 1 queryset com `select_related("proteina_principal", "proteina_secundaria", "opcao_vegana", "guarnicao", "bebida", "fruta")` + `prefetch_related("acompanhamentos", "saladas", "bebidas", "sobremesas")`.
     - Monta dicionário estruturado **sem qualquer PII** (contendo apenas nomes, tipos, kcal, ingredientes e tarifas de refeição) e armazena em `cache` (`bandex:publico:cardapio:<segunda_iso>`, TTL `300s`).
     - Lê estado atual de `ConfiguracaoOperacional` (Café/Almoço/Jantar Aberto, Fechado ou Bloqueio Temporário — nunca expor notas administrativas internas).
   - `CardapioPublicoAPIView(View)` em `GET /api/v1/publico/cardapio-semana/` (`name="api_cardapio_publico"`): retorna o mesmo payload JSON cacheado para painéis/TVs do campus ou apps estudantis.
2. **Invalidação de Cache em `core/signals.py`:**
   - Adicionar `post_save`/`post_delete` em `CardapioRefeicao` invalidando `bandex:publico:cardapio:<segunda_iso>` da semana correspondente, e em `ConfiguracaoOperacional` invalidando a chave de status de turno.
3. **Criar `templates/publico/cardapio_semana.html` (estendendo `base.html`):**
   - Banner ao vivo no topo exibindo status de funcionamento e tarifas (`Café`, `Almoço`, `Jantar`).
   - Seletor `← Semana Anterior | Esta Semana | Próxima Semana →` respeitando os limites `±30 dias`.
   - Grid/tabs mobile-first por dia da semana com badge **HOJE** no dia atual e cards por turno (`Café`, `Almoço`, `Jantar`), destacando a **Opção Vegana** com selo verde, total calórico (`kcal`) e `<details>` expansível *"Ver ingredientes"*.
4. **Links de descoberta:** adicionar link/botão discreto `"🍽️ Ver Cardápio da Semana"` em `templates/auth/login.html` e na navbar para visitantes não autenticados (`templates/base.html:106-110`).

#### 4. Armadilhas Conhecidas (Pitfalls)
- **Zero PII:** nunca serializar usuários, operadores, comensais previstos ou notas internas no endpoint público.
- **Compatibilidade sem `UPG-11`:** se `UPG-11` ainda não foi executado, o `django.core.cache.cache` padrão já funciona usando `LocMemCache` default do Django; mantenha chaves prefixadas e simples.

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_public_menu.py`)
- `test_cardapio_publico_acessivel_sem_login_html_e_json`: `GET /cardapio/` e `GET /api/v1/publico/cardapio-semana/` retornam 200 sem autenticação.
- `test_clamp_datas_extremas_impede_scraping`: `?semana=1990-01-01` ou `?semana=2099-01-01` cai para semana válida sem erro 500.
- `test_resposta_publica_nao_expoe_pii`: verifica ausência de matrículas, nomes de funcionários/estudantes e comensais previstos no HTML/JSON.
- `test_invalidação_cache_ao_salvar_cardapio`: salvar novo `CardapioRefeicao` reflete imediatamente na próxima requisição a `/api/v1/publico/cardapio-semana/`.

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py test core.tests.test_public_menu core.tests.test_security_audit --verbosity=2
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(publico): cria página pública e API cacheada do cardápio semanal`

---

### UPG-06 — Portaria / Catraca 2.0: Sync Ao Vivo, Histórico Persistente, Debounce, Estorno Imutável (`EstornoAcesso`), Áudio e Atalhos

- **Onda:** 2 | **Prioridade:** P1 | **Impacto:** Muito Alto | **Esforço:** G | **Dependências:** `UPG-02`, `UPG-03` | **Exige Migration?** Sim (`EstornoAcesso`)

#### 1. Diagnóstico & Evidência no Código Atual
1. **Desconexão ao vivo em turnos e emergência:** `EstadoPontoAPIView` (`core/views/gate_views.py:140-161`) já retorna `turno_ativo` e `bloqueio_emergencia`, porém `gate_monitor.js` ignora os dois campos e `gate_operator.js` nem sequer consulta `/api/v1/portaria/estado/<codigo>/`. Se a gestão fecha o turno ou aciona Bloqueio de Emergência, ambas as telas continuam exibindo o turno como aberto.
2. **Histórico volátil na tela do operador:** `OperadorCatracaView` (`gate_views.py:69-81`) não consulta logs recentes; `#history-list` (`templates/portaria/operador.html:84`, `gate_operator.js:279-314`) existe apenas em RAM do navegador e desaparece ao pressionar F5.
3. **Sem debounce contra bipagem dupla de leitor óptico:** em `GateAccessService.processar_leitura_catraca` (`gate_service.py:40-429`), uma leitura acidental de 300ms gera imediatamente negação/aviso de repetição, piscando vermelho/amarelo no visor do estudante logo após o verde.
4. **Impossível desfazer entrada acidental:** como `LogAcessoBandejao` herda `ImmutableLedgerModel`, não existe modelo compensatório para cancelar um check-in errado e devolver saldo/cota.
5. **Áudio e atalhos:** `gate_operator.js` não tem feedback sonoro; `gate_monitor.js:98-171` não tem botão mudo nem aviso quando o navegador bloqueia `AudioContext` por autoplay (comum em janela aberta via `window.open(..., "noopener,noreferrer")` em `gate_operator.js:323`).

#### 2. Mapa de Arquivos
- `[MODIFY] core/models.py` (novo modelo `EstornoAcesso(ImmutableLedgerModel)`)
- `[NEW] core/migrations/0009_estornoacesso.py` (via `makemigrations`)
- `[MODIFY] core/services/gate_service.py`
- `[MODIFY] core/services/analytics_service.py`
- `[MODIFY] core/services/consumo_analytics_service.py`
- `[MODIFY] core/views/gate_views.py`
- `[MODIFY] core/views/__init__.py`
- `[MODIFY] core/urls.py`
- `[MODIFY] templates/portaria/operador.html`
- `[MODIFY] templates/portaria/monitor_estudante.html`
- `[MODIFY] static/js/gate_operator.js`
- `[MODIFY] static/js/gate_monitor.js`
- `[MODIFY] core/tests/test_gate_rules.py`

#### 3. Especificação Técnica Passo a Passo
1. **Novo modelo imutável `EstornoAcesso(ImmutableLedgerModel)` em `core/models.py`:**
   ```python
   class EstornoAcesso(ImmutableLedgerModel):
       log_acesso = models.OneToOneField(
           LogAcessoBandejao,
           on_delete=models.PROTECT,
           related_name="estorno",
       )
       transacao_estorno = models.OneToOneField(
           TransacaoFinanceira,
           on_delete=models.SET_NULL,
           null=True,
           blank=True,
           related_name="estorno_acesso",
       )
       motivo = models.CharField(max_length=255)
       operador = models.ForeignKey(
           settings.AUTH_USER_MODEL,
           on_delete=models.PROTECT,
           related_name="estornos_acesso_realizados",
       )
       criado_em = models.DateTimeField(auto_now_add=True)
   ```
   Gerar migration via `makemigrations`.
2. **Debounce e Estorno em `core/services/gate_service.py`:**
   - **Debounce de 3s em `processar_leitura_catraca`:** após localizar `estudante` (e antes da checagem de limites das linhas `140+`), se `not autorizado_operador` e existir `LogAcessoBandejao.objects.filter(estudante=estudante, ponto_entrada=ponto, tipo_refeicao=refeicao_ativa, data_referencia=hoje, acesso_liberado=True, estorno__isnull=True, data_hora__gte=agora - timedelta(seconds=3)).exists()`:
     - NÃO gravar novo `LogAcessoBandejao` e NÃO sobrescrever `ponto.ultimo_evento_payload`.
     - Retornar dict benigno: `{"acesso_liberado": True, "duplicidade_leitor": True, "codigo": "DUPLICIDADE_LEITOR", "mensagem": "Leitura repetida do leitor ignorada (aguarde 3s).", ...}`.
   - **Cotas excluindo estornos:** em TODAS as queries `LogAcessoBandejao.objects.filter(..., acesso_liberado=True)` dentro de `gate_service.py` (café, almoço, jantar, troca do dia anterior/hoje), acrescentar `estorno__isnull=True`. Aplicar também `estorno__isnull=True` em `AnalyticsService` (`analytics_service.py`) e `ConsumoAnalyticsService` (`consumo_analytics_service.py`).
   - **Método `@classmethod @transaction.atomic def estornar_acesso(cls, log_id: int, operador, motivo: str, janela_minutos: int = 5) -> EstornoAcesso`:**
     - Validar `motivo` não vazio; travar `log = LogAcessoBandejao.objects.select_for_update().select_related("estudante").get(pk=log_id)`.
     - Exigir `log.acesso_liberado is True` e `not hasattr(log, "estorno")` (`EstornoAcesso.objects.filter(log_acesso=log).exists()`).
     - Se `not funcionario_pode_admin(operador)`: exigir `(timezone.now() - log.data_hora) <= timedelta(minutes=janela_minutos)`.
     - Se `log.estudante` e `log.valor_debitado > Decimal("0.00")`: travar `Estudante.objects.select_for_update()`, verificar limite `MAX_SALDO_ESTUDANTE`, creditar via `F("saldo") + log.valor_debitado`, e criar `TransacaoFinanceira(estudante=..., tipo=TipoTransacao.AJUSTE_ESTORNO, valor=log.valor_debitado, saldo_anterior=..., saldo_posterior=..., codigo_documento=f"EST-LOG-{log.pk}", log_acesso_origem=log, operador=operador)`.
     - Criar e retornar `EstornoAcesso`.
3. **Views e APIs (`core/views/gate_views.py` + `core/urls.py`):**
   - Em `OperadorCatracaView.get_context_data`: passar `contadores_hoje` (`liberadas`, `bloqueadas`, `trocas` com `estorno__isnull=True`) e `historico_inicial` (últimos 15 logs do `ponto` hoje em JSON via `|json_script`).
   - Em `EstadoPontoAPIView`: quando `funcionario_pode_catraca(request.user)` for True, incluir `contadores_hoje` no JSON; suportar cabeçalho `ETag` baseado em `ultimo_evento_id + refeicao_ativa + bloqueio_emergencia` (retornando `304` se `If-None-Match` bater).
   - Adicionar `HistoricoPontoAPIView(PermissaoCatracaMixin)` (`GET /api/v1/portaria/historico/<slug:codigo_ponto>/`) e `EstornarAcessoAPIView(PermissaoCatracaMixin)` (`POST /api/v1/portaria/estornar/<int:log_id>/`).
4. **Frontend (`operador.html`, `monitor_estudante.html`, `gate_operator.js`, `gate_monitor.js`):**
   - Polling a cada `5s` em `gate_operator.js` (pausado quando `document.hidden`) consultando `EstadoPontoAPIView`, atualizando o badge de turno/emergência no header e retransmitindo `STATUS_TURNO` via `BroadcastChannel` para `gate_monitor.js` (que exibe overlay vermelho claro em `bloqueio_emergencia=True`).
   - Hidratar `#history-list` no carregamento + renderizar botão `"Desfazer"` (visível nos primeiros 5 min ou para admin) que confirma via `BandexUI.confirm` e chama `/api/v1/portaria/estornar/<id>/`.
   - Atalhos de teclado: `F2`/`Enter` confirma liberação pendente (`gate_operator.js:175-231`), `Escape` descarta leitura pendente, `F4` abre/foca visor, `/` foca `#qr-input`, com barra de atalhos no rodapé de `operador.html`.
   - Som: toggle `"🔊 Som"` (`localStorage`) em `operador.html` compartilhando tons curtos + banner `"Clique para ativar o áudio"` em `monitor_estudante.html` caso `audioCtx.state === 'suspended'`.
   - Botão opcional `"📷 Câmera QR"` colapsável em `operador.html` utilizando `BarcodeDetector` nativo do navegador (exibindo `BandexUI.toast` amigável se o navegador não suportar câmera/BarcodeDetector, sem CDN externa).

#### 4. Armadilhas Conhecidas (Pitfalls)
- Nunca quebrar `ImmutableLedgerModel`: **nunca** dê `.save()` ou `.delete()` em `LogAcessoBandejao` ao estornar! A tabela `EstornoAcesso` + nova `TransacaoFinanceira(AJUSTE_ESTORNO)` é o único caminho válido.
- `EstadoPontoAPIView` sem login é usado pelo visor público do estudante: **nunca** exponha lista de matrículas/logs no endpoint sem checar `funcionario_pode_catraca(request.user)` (preservar `_sanitizar_payload_visor` para anônimos).
- No teste de debounce de 3s, passe `data_hora_customizada` nos testes para evitar `time.sleep(3)`.

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_gate_rules.py`)
- `test_debounce_leitura_duplicada_3_segundos`: 2 leituras seguidas em 1s para o mesmo aluno na mesma catraca retornam `duplicidade_leitor=True`, criam apenas 1 `LogAcessoBandejao` e debitam 1 única vez.
- `test_estorno_acesso_devolve_saldo_e_libera_cota_sem_violar_ledger`: liberar almoço (débito R$ 1,45) -> estornar -> verificar `Estudante.saldo` restaurado, criação de `EstornoAcesso` + `TransacaoFinanceira(AJUSTE_ESTORNO)`, `LogAcessoBandejao` intacto, e aluno volta a poder entrar no almoço na 1ª entrada regular.
- `test_estorno_acesso_bloqueia_operador_apos_janela_5_minutos_mas_permite_admin`
- `test_estado_ponto_nao_vaza_historico_para_anonimo`

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run; if ($?) { .venv\Scripts\python.exe manage.py test core.tests.test_gate_rules core.tests.test_security_audit --verbosity=2 }
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(portaria): adiciona sync de turno, debounce 3s, estorno imutável e atalhos`

---

### UPG-07 — Central de Créditos 2.0: Estorno Financeiro Auditável, Extrato, Recibo Térmico 80mm e Fechamento de Caixa

- **Onda:** 2 | **Prioridade:** P1 | **Impacto:** Alto | **Esforço:** G | **Dependências:** `UPG-02`, `UPG-03` | **Exige Migration?** Sim (`TransacaoFinanceira`)

#### 1. Diagnóstico & Evidência no Código Atual
1. **`TipoTransacao.AJUSTE_ESTORNO` sem uso (`core/constants.py:120`):** não há serviço nem tela para estornar recarga digitada no valor errado ou creditada na matrícula errada; operadores não têm alternativa legal além de mexer no Django Admin (corrompendo a conciliação saldo vs livro-razão).
2. **`ultimas_recargas` morta (`core/views/central_views.py:41-43`):** a consulta roda em todo `GET /central/` e nunca é renderizada em `templates/central/index.html`.
3. **Reload destrutivo pós-recarga (`templates/central/index.html:536`):** `setTimeout(() => window.location.reload(), 1500)` apaga a busca atual e impede imprimir um comprovante na hora, embora `AdicionarSaldoAPIView` (`central_views.py:135-145`) já retorne todos os dados do recibo (`transacao_id`, `codigo_documento`, `saldo_anterior`, `saldo_atual`, `horario`).
4. **Sem extrato financeiro do aluno e sem fechamento de caixa diário por operador.**

#### 2. Mapa de Arquivos
- `[MODIFY] core/models.py` (`TransacaoFinanceira`: adicionar `transacao_origem` e `motivo`)
- `[NEW] core/migrations/0010_transacaofinanceira_estorno_campos.py` (ou próximo sequencial via `makemigrations`)
- `[MODIFY] core/services/credit_service.py`
- `[MODIFY] core/views/central_views.py`
- `[MODIFY] core/views/__init__.py`
- `[MODIFY] core/urls.py`
- `[MODIFY] templates/central/index.html`
- `[NEW] templates/central/fechamento_caixa.html`
- `[MODIFY] core/tests/test_credits.py`

#### 3. Especificação Técnica Passo a Passo
1. **Expandir `TransacaoFinanceira` (`core/models.py:972-1018`) + migration:**
   - Adicionar `transacao_origem = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="estornos")` e `motivo = models.CharField(max_length=255, blank=True, default="")`.
   - **Manter `chk_transacao_valor_positivo` (`valor__gt=0.00`, L1014-1017):** a direção do ajuste (`CREDITO` vs `DEBITO`) é determinada comparando `saldo_posterior > saldo_anterior` vs `saldo_posterior < saldo_anterior`.
2. **Estorno e Ajuste em `CreditService` (`core/services/credit_service.py`):**
   - `estornar_transacao(cls, transacao_id: int, operador, motivo: str) -> Tuple[Estudante, TransacaoFinanceira]` (`@transaction.atomic`):
     - Exigir `motivo` com pelo menos 5 caracteres e `operador` válido.
     - Buscar transação original; proibir estornar outra `AJUSTE_ESTORNO`; verificar `not orig.estornos.exists()` (impede duplo estorno).
     - Travar `Estudante.objects.select_for_update().get(pk=orig.estudante_id)`.
     - Se `orig.tipo == TipoTransacao.RECARGA` (ou `orig.saldo_posterior > orig.saldo_anterior`): o estorno **debita** `orig.valor`; validar `estudante.saldo >= orig.valor` (para respeitar `chk_estudante_saldo_nao_negativo`), senão levantar `ValidationError("Saldo atual do estudante é insuficiente para estornar integralmente esta recarga.")`.
     - Se `orig.tipo == TipoTransacao.DEBITO_REFEICAO`: o estorno **credita** `orig.valor`; validar `estudante.saldo + orig.valor <= MAX_SALDO_ESTUDANTE`.
     - Atualizar saldo via `F("saldo") +/- valor`, refresh, e criar `TransacaoFinanceira(tipo=TipoTransacao.AJUSTE_ESTORNO, valor=orig.valor, saldo_anterior=..., saldo_posterior=..., codigo_documento=f"EST-{orig.pk}", motivo=motivo.strip(), transacao_origem=orig, operador=operador)`.
   - `ajustar_saldo(cls, matricula: str, valor: Decimal, operacao: str, codigo_documento: str, motivo: str, operador)`: aceita `operacao in ("CREDITO", "DEBITO")` para correções manuais administrativas auditadas.
3. **Novas Views e APIs (`core/views/central_views.py` + `core/urls.py`):**
   - `ExtratoEstudanteAPIView(PermissaoCentralMixin, View)` (`GET /api/v1/central/estudante/<int:pk>/extrato/`): retorna últimas 30 `TransacaoFinanceira` do aluno + agregados (`total_recarregado`, `total_debitado`, `total_estornado`) + flag `pode_estornar = funcionario_pode_admin(request.user)`.
   - `EstornarTransacaoAPIView(PermissaoAdminMixin, View)` (`POST /api/v1/central/estorno/`): **exige `PermissaoAdminMixin`** para evitar que operador comum estorne recarga em espécie após recebimento!
   - `FechamentoCaixaView(PermissaoCentralMixin, View)` (`GET /central/fechamento/`) + `FechamentoCaixaCSVView(PermissaoCentralMixin, View)` (`GET /central/fechamento/exportar-csv/`): filtra por `?data=YYYY-MM-DD` (default hoje) usando range indexado (`inicio_dia`..`fim_dia`), agrupa por operador (`operador__username`, qtd e soma de `RECARGA` vs `AJUSTE_ESTORNO`), e exporta CSV com sanitização anti-Formula Injection e `'matricula'` formatada como texto.
4. **Frontend (`templates/central/index.html` e `fechamento_caixa.html`):**
   - Acima do input de valor em `central/index.html:76-93`, adicionar pílulas de valor rápido: `R$ 5,00`, `R$ 10,00`, `R$ 20,00`, `R$ 50,00`, `5 Almoços`, `10 Almoços`.
   - Ao confirmar recarga com sucesso: atualizar `saldo` no array `estudantes` / `estudanteSelecionado` em Alpine (removendo `window.location.reload()` de `L536`!), exibir modal/card de recibo com botão **"🖨️ Imprimir Comprovante (80mm)"** e área `@media print` dedicada.
   - Adicionar botão **"📄 Extrato"** nas linhas/card do estudante abrindo drawer/modal com o histórico vindo de `/extrato/`, incluindo botão `"Estornar"` (exibido se `pode_admin`) que pede motivo e chama `/api/v1/central/estorno/`.
   - Renderizar painel recolhível **"Últimas Recargas do Caixa"** usando `ultimas_recargas` já entregue pela view, mais botão de atalho para **Fechamento do Caixa**.

#### 4. Armadilhas Conhecidas (Pitfalls)
- Nunca tentar criar `TransacaoFinanceira` com `valor` negativo (`chk_transacao_valor_positivo` em `core/models.py:1014-1017` bloqueia no banco!); sempre gravar `valor > 0` e refletir a subtração em `saldo_anterior` / `saldo_posterior`.
- Na tela de `central/index.html`, preservar o estado da busca incremental ao remover `window.location.reload()`, atualizando tanto a lista reativa quanto o card único selecionado.

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_credits.py`)
- `test_estorno_recarga_sucesso_atualiza_saldo_e_cria_ajuste_positivo`
- `test_estorno_recarga_bloqueado_quando_saldo_insuficiente_e_duplo_estorno`
- `test_endpoint_estorno_bloqueia_operador_central_com_403_e_permite_admin`
- `test_extrato_estudante_e_fechamento_caixa_csv_sanitizado`

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run; if ($?) { .venv\Scripts\python.exe manage.py test core.tests.test_credits core.tests.test_security_audit --verbosity=2 }
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(central): adiciona estorno auditável, extrato, recibo térmico e fechamento`

---

### UPG-08 — Gestão em Lote de Estudantes: Importação CSV/XLSX (2 Etapas) e Ações Semestrais de Elegibilidade

- **Onda:** 2 | **Prioridade:** P1 | **Impacto:** Alto | **Esforço:** M | **Dependências:** `UPG-02`, `UPG-03` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
1. `core/views/central_views.py:59-80` e `core/admin.py:70-82` só permitem cadastrar/editar estudantes um a um. No início de cada semestre letivo, o RU precisa importar centenas de calouros e bloquear (`TRANCADO`/`FORMADO`/`DESLIGADO`) ou atualizar categorias (`BOLSISTA`/`ALOJADO`) em lote.
2. Em `core/views/admin_views.py:620`, `AnaliseAlunosListView` já recebe `status_filtro = self.request.GET.get("status", "")` e filtra o queryset, **mas `templates/administracao/analise_alunos.html` nem sequer possui o `<select name="status">`!**

#### 2. Mapa de Arquivos
- `[NEW] core/services/student_batch_service.py`
- `[NEW] templates/central/importar_estudantes.html`
- `[NEW] core/tests/test_student_batch.py`
- `[MODIFY] core/views/central_views.py`
- `[MODIFY] core/views/admin_views.py`
- `[MODIFY] core/views/__init__.py`
- `[MODIFY] core/urls.py`
- `[MODIFY] templates/central/index.html`
- `[MODIFY] templates/administracao/analise_alunos.html`

#### 3. Especificação Técnica Passo a Passo
1. **Criar `core/services/student_batch_service.py`:**
   - `validar_planilha(arquivo_upload, max_bytes=5*1024*1024) -> dict`:
     - Aceita `.csv` (`utf-8-sig` / `utf-8` / fallback `latin-1`, delimitador detectado `;` ou `,`) e `.xlsx` (`openpyxl.load_workbook(..., read_only=True, data_only=True)`).
     - **Atenção crítica:** em `.xlsx`, ler coluna `matricula` convertendo células `int` sem perda quando possível ou exigindo texto, porém alertando se Excel converteu para float/notação científica; validar com `validar_matricula_estrita`.
     - Colunas esperadas: obrigatórias `matricula`, `nome_completo`, `categoria`; opcionais `status_elegibilidade` (default `ATIVO`), `pronome` (default `Ele/Dele`), `motivo_inelegibilidade`.
     - Detectar duplicidades dentro da própria planilha, erros de categoria/status inválidos, e classificar linhas válidas em `novos` vs `atualizacoes` (comparando com `Estudante.objects.filter(matricula__in=...)`).
   - `aplicar_importacao(linhas_validas: list[dict], operador) -> dict` (`@transaction.atomic`):
     - Usar `Estudante.objects.bulk_create(...)` e `bulk_update(...)`.
     - **REGRA R9 OBRIGATÓRIA:** para todo item onde `categoria in (CategoriaEstudante.BOLSISTA, CategoriaEstudante.ALOJADO)`, definir explicitamente `permite_dois_almocos_por_janta = True` e `permite_duas_jantas_por_almoco = True`, porque `bulk_*` não chama `Estudante.save()`.
     - **Nunca** sobrescrever `Estudante.saldo` em importação cadastral!
   - `atualizar_elegibilidade_lote(estudante_ids: list[int], novo_status: str, motivo: str, operador) -> int`: valida `novo_status in StatusElegibilidade.values`, exige `motivo` se `novo_status != ATIVO`, atualiza em transação e registra `logger.info(...)`.
2. **Views e Rotas:**
   - `EstudanteImportarView(PermissaoCentralMixin, View)` (`GET/POST /central/estudantes/importar/`): etapa 1 valida e armazena o lote validado no `cache` sob chave `bandex:import:<uuid>` com escopo do `request.user.pk` por 15 minutos (enviando só o `token` no form de confirmação — nunca confiar em JSON editável via POST!); etapa 2 executa `aplicar_importacao`.
   - `EstudanteModeloCSVView(PermissaoCentralMixin, View)` (`GET /central/estudantes/modelo-csv/`): gera CSV modelo com exemplos preservando zeros à esquerda.
   - `EstudanteExportarCSVView(PermissaoCentralMixin, View)` (`GET /central/estudantes/exportar-csv/`): exporta alunos filtrados sanitizando contra Formula Injection e envolvendo matrícula em `'00001'`.
   - `EstudanteAcaoLoteView(PermissaoAdminMixin, View)` (`POST /administracao/alunos/acao-lote/`): aplica mudança em lote de `status_elegibilidade` nos IDs marcados em `analise_alunos.html`.
3. **Templates:** criar `templates/central/importar_estudantes.html` (fluxo 2 etapas com tabela de prévia e erros por linha), adicionar link `"📥 Importar / Exportar"` em `central/index.html`, e adicionar `<select name="status">` + checkboxes de seleção em massa em `templates/administracao/analise_alunos.html`.

#### 4. Armadilhas Conhecidas (Pitfalls)
- Nunca passar linhas pré-validadas da Etapa 1 para Etapa 2 em `<input type="hidden">` (risco de adulteração); usar token temporário em `django.core.cache` vinculado ao `request.user.pk`.
- Sempre fechar `workbook.close()` no `read_only=True` do `openpyxl` em bloco `try/finally` para não vazar file handles no Windows.
- Em exports CSV de estudantes, aplicar o mesmo helper `_safe_csv` contra Formula Injection (`=`, `+`, `-`, `@`, `|`, `\t`, `\r`, `\n`).

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_student_batch.py`)
- `test_importar_csv_preserva_zeros_a_esquerda_e_ativa_troca_bolsista`: matricula `"00000000042"` como `BOLSISTA` entra exatamente com 11 dígitos e `permite_dois_almocos_por_janta=True`.
- `test_importar_xlsx_com_linha_invalida_nao_grava_nada_e_reporta_erro`
- `test_importacao_nao_altera_saldo_existente_em_atualizacao`
- `test_acao_lote_analise_alunos_restrita_a_admin`

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py test core.tests.test_student_batch core.tests.test_matricula core.tests.test_security_audit --verbosity=2
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(central): adiciona importação CSV/XLSX em 2 etapas e ações em lote de alunos`

---

### UPG-09 — Cardápios & Nutrição 2.0: Grade Semanal, Clonagem de Semana, Editor Visual de Ficha Técnica (`ComponenteIngrediente`) e Calendário Acadêmico Web

- **Onda:** 2 | **Prioridade:** P1 | **Impacto:** Muito Alto | **Esforço:** G | **Dependências:** `UPG-03`, `UPG-04` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
1. **Armadilha silenciosa de explosão de estoque (`templates/cardapios/componente_form.html:83-89` + `core/models.py:409-464`):** ao cadastrar um prato novo na web, `ComponenteCardapioForm` (`core/forms.py:281-303`) grava apenas texto livre em `ingredientes` e omite `categoria_proteica` e `metodo_cocao` (usados pela IA!). Enquanto isso, `KitchenRequisitionService` (`kitchen_requisition_service.py:153`) e `ProcurementService` (`procurement_service.py:184`) só leem `ComponenteIngrediente` (`itens_ficha_tecnica`) — que só existe no `/admin/`. Todo prato criado pela UI web explode para **0 kg** nas requisições da cozinha!
2. **Sem catálogo web para editar ou desativar `ComponenteCardapio` (`core/urls.py:39`):** só existe `/cardapios/componentes/novo/`.
3. **Sem Grade Semanal nem Clonagem de Semana (`cardapios_list.html`):** a visualização é apenas uma lista corrida de cards, exigindo cadastrar 21 refeições uma a uma toda semana.
4. **Duplicação de 8x em `templates/administracao/cardapio_cadastrar.html`:** linhas `240-670` repetem 8 vezes o mesmo markup do seletor autocomplete (~1.246 linhas / 81 KB).
5. **`CalendarioAcademico` (`core/models.py:467-492`) preso no `/admin/`:** sem tela web para marcar feriados, recessos ou semanas de provas que alimentam o LightGBM.

#### 2. Mapa de Arquivos
- `[NEW] templates/cardapios/componentes_list.html`
- `[NEW] templates/cardapios/_componente_picker.html`
- `[NEW] templates/administracao/calendario_academico.html`
- `[NEW] core/tests/test_cardapios_avancado.py`
- `[MODIFY] core/forms.py`
- `[MODIFY] core/services/menu_service.py`
- `[MODIFY] core/views/admin_views.py`
- `[MODIFY] core/views/__init__.py`
- `[MODIFY] core/urls.py`
- `[MODIFY] templates/cardapios/componente_form.html`
- `[MODIFY] templates/cardapios/_cardapios_nav.html`
- `[MODIFY] templates/administracao/_admin_nav.html`
- `[MODIFY] templates/administracao/cardapios_list.html`
- `[MODIFY] templates/administracao/cardapio_cadastrar.html`

#### 3. Especificação Técnica Passo a Passo
1. **Expandir `ComponenteCardapioForm` + `ComponenteIngredienteFormSet` (`core/forms.py`):**
   - Adicionar `categoria_proteica` (ChoiceField/datalist compatível com `CATEGORIAS_PROTEINA_MAP` de `demand_forecasting_service.py:25-38`), `metodo_cocao` e `ativo` ao `ComponenteCardapioForm` (com classes `dark:`).
   - Criar `ComponenteIngredienteFormSet = inlineformset_factory(ComponenteCardapio, ComponenteIngrediente, fields=["insumo", "quantidade_liquida_porcao"], extra=1, can_delete=True)` usando `Insumo.objects.filter(ativo=True).order_by("nome")`.
   - Note que `ComponenteIngrediente.save()` (`core/models.py:454-461`) já calcula automaticamente `quantidade_bruta_porcao = quantidade_liquida_porcao * insumo.fator_correcao`!
   - Atualizar `ComponenteCreateView` e adicionar `ComponenteListView`, `ComponenteUpdateView`, `ComponenteToggleAtivoView` (`PermissaoCardapiosMixin`) em `/cardapios/componentes/`, `/cardapios/componentes/<int:pk>/editar/`, `/cardapios/componentes/<int:pk>/toggle/`.
   - Atualizar `templates/cardapios/componente_form.html` para renderizar a tabela interativa de Ficha Técnica (mostrando Insumo, Unidade, Quantidade Líquida, Fator de Correção, Quantidade Bruta calculada e Custo Estimado por Porção em R$, além de botão *"Gerar resumo textual automaticamente"* preenchendo `ingredientes`).
2. **Grade Semanal + Clonar Semana + Gráfico Calórico (`cardapios_list.html` + `MenuService`):**
   - Em `CardapioListCreateView`, suportar `?visao=grade|lista&semana=YYYY-MM-DD` (default `grade` ou preservando compatibilidade com testes de lista). Na visão `grade`, montar matriz 7 dias (Seg–Dom) × 3 turnos (`CAFE`, `ALMOCO`, `JANTAR`). Slots vazios renderizam botão `"+ Planejar"` apontando para `/cardapios/novo/?data=YYYY-MM-DD&turno=...` (`CardapioCadastrarView.get` pré-seleciona data e turno!).
   - Adicionar faixa Chart.js na visão semanal mostrando kcal médias diárias vs meta PNAE (`750–1200 kcal`) + distribuição proteica da semana.
   - Em `MenuService`: implementar `duplicar_semana(cls, segunda_origem: date, segunda_destino: date, turnos: Optional[list[str]] = None, sobrescrever: bool = False) -> dict` (`@transaction.atomic`), copiando FKs e M2Ms (`acompanhamentos`, `saladas`, `bebidas`, `sobremesas`) e recalculando `calorias_totais`. Expor via `POST /cardapios/duplicar-semana/` e modal em `cardapios_list.html`.
3. **Modularizar `cardapio_cadastrar.html`:** extrair o bloco picker repetido 8 vezes (`L240-670`) para `templates/cardapios/_componente_picker.html` passando variáveis via `{% include ... with ... %}`.
4. **Calendário Acadêmico Web (`/administracao/calendario/`):**
   - `CalendarioAcademicoView(PermissaoAdminMixin, View)` + `POST /administracao/calendario/aplicar-periodo/` em `core/urls.py` + link em `_admin_nav.html`. Renderizar grade mensal colorida por status (Letivo, Provas, Recesso, Feriado, Emenda) + formulário em lote (`data_inicio`, `data_fim`, `semana_semestre`, flags booleanas, `descricao`) chamando `CalendarioAcademico.objects.update_or_create`.

#### 4. Armadilhas Conhecidas (Pitfalls)
- Em `CardapioListCreateView`, verificar testes existentes em `test_cardapio_refactor_fase2.py` e `test_views.py`: manter no contexto os nomes antigos usados pelos testes (`cardapios`, `page_obj`, etc.) mesmo quando `visao=grade`.
- No `ComponenteIngredienteFormSet`, impedir duplicação do mesmo `insumo` no mesmo componente (exibir erro de validação amigável antes do `IntegrityError` da `UniqueConstraint` `unique_insumo_por_componente`).
- Na Grade Semanal em desktop, garantir que os 7 dias fiquem organizados sem gerar barra de rolagem horizontal indesejada na janela principal (ou usar grid compacto `grid-cols-1 md:grid-cols-7` com texto resumido e clique para detalhe).

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_cardapios_avancado.py`)
- `test_criar_e_editar_componente_com_ficha_tecnica_bom_alimenta_requisicao`: criar prato com `ComponenteIngrediente`, gerar requisição via `KitchenRequisitionService` e confirmar demanda bruta > 0.
- `test_duplicar_semana_respeita_sobrescrever_false_e_true`
- `test_grade_semanal_carrega_slots_e_preenche_novo_cardapio_por_querystring`
- `test_calendario_academico_aplicar_periodo_lote_restrito_a_admin`

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py test core.tests.test_cardapios_avancado core.tests.test_cardapio_refactor_fase2 core.tests.test_menu_kcal --verbosity=2
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(cardapios): adiciona grade semanal, clonagem, editor BOM e calendário acadêmico`

---

### UPG-10 — Reestruturação Completa & Saneamento Sanitário do Módulo de Estoque (`10A` → `10D`)

- **Onda:** 2 | **Prioridade:** P0/P1 | **Impacto:** Crítico | **Esforço:** GG (dividido em 4 sub-commits obrigatórios) | **Dependências:** `UPG-02`, `UPG-03`, `UPG-04` | **Exige Migration?** Sim (`10C`)

> **REGRA DE REFERÊNCIA CRUZADA:** A especificação detalhada de telas, KPIs, wireframes, modelos (`NotaFiscalEntrada`, `Insumo.local_armazenamento_padrao`, `InventarioEstoque.modo_cego`), APIs e pacote `core/views/estoque/` já está integralmente documentada em [`docs/PLANO_REESTRUTURACAO_MODULO_ESTOQUE.md`](PLANO_REESTRUTURACAO_MODULO_ESTOQUE.md). **Leia aquele arquivo antes de iniciar cada sub-fase.** Abaixo estão as ordens de execução com o **delta pós-auditoria `3e1c71f`** e **3 bugs novos críticos** encontrados nesta varredura.

#### 1. Delta Real Pós-Commit `3e1c71f` (O Que Já Foi Resolvido vs Novos Bugs)
- **Já implementado no código atual (NÃO refazer):**
  - `_verificar_local_em_inventario(local_id)` já existe e já é chamado em `StockEngineService` (`stock_engine_service.py:92-99, 381, 461, 546-547`).
  - Vazamento de `str(e)` de exceções genéricas (`BUG-08` no plano antigo) já foi sanitizado para mensagem genérica + `logger.exception` em `estoque_views.py:208-211, 281-284`.
  - `MovimentacaoEstoque` já herda `ImmutableLedgerModel` (`core/models.py:47-59`).
- **3 Novos Bugs Críticos adicionados ao escopo (executar na sub-fase `UPG-10A`):**
  1. **Crash HTTP 500 ao abrir segundo inventário no mesmo local (`core/views/estoque_views.py:476-483`):** `InventarioEstoqueListView.post` faz `InventarioEstoque.objects.create(...)` sem checar se já existe `InventarioEstoque(local=local, status__in=[ABERTO, CONCILIADO])` nem capturar `IntegrityError` da constraint `uniq_inventario_aberto_por_local` (`models.py:1311-1315`). Deve validar antes e redirecionar com `messages.error` claro apontando para o inventário aberto!
  2. **Inventário aberto trava o almoxarifado sem botão Cancelar (`core/views/estoque_views.py:534-655` + `templates/estoque/inventario_contagem.html:96,135-144`):** não existe `StockEngineService.cancelar_inventario()`, nem handler `acao == "cancelar"` na view, e o template testa `inventario.status != 'APROVADO'` em vez de `inventario.status == 'ABERTO'` (exibindo campos editáveis mesmo se `CANCELADO`!).
  3. **Impossibilidade de cancelar `RequisicaoProducao` + bug `cardapios_sem_req` (`core/views/estoque_views.py:312-319, 378-400`):** não existe `KitchenRequisitionService.cancelar_requisicao_producao()`; além disso, `RequisicoesProducaoListView.get` usa `requisicoes_estoque__isnull=True`, fazendo com que cardápios cuja requisição foi cancelada nunca voltem a aparecer para gerar nova requisição! Corrigir para `.exclude(requisicoes_estoque__status__in=[StatusRequisicaoProducao.APROVADA, StatusRequisicaoProducao.DISPENSADA])`.

#### 2. Divisão Obrigatória em 4 Sub-fases Atômicas (1 Commit Cada)

##### Sub-fase `UPG-10A` — Saneamento Sanitário, Bugs P0 e Fluxo de Cancelamento
- **Arquivos:** `[MODIFY] core/services/stock_engine_service.py`, `[MODIFY] core/services/kitchen_requisition_service.py`, `[MODIFY] core/models.py`, `[MODIFY] core/views/estoque_views.py`, `[MODIFY] templates/estoque/dashboard.html`, `[MODIFY] templates/estoque/insumo_lotes.html`, `[MODIFY] templates/estoque/requisicoes_list.html`, `[MODIFY] templates/estoque/requisicao_detail.html`, `[MODIFY] templates/estoque/inventario_contagem.html`, `[MODIFY] templates/estoque/avaria_form.html`, `[NEW] core/management/commands/processar_lotes_vencidos.py`.
- **Passos:**
  1. Em `StockEngineService.obter_resumo_kpis_almoxarifado()` (`stock_engine_service.py:570-645`): separar `capital_util_reais` (lotes `ATIVO` e `data_validade__gte=hoje`), `capital_vencido_reais` (`data_validade__lt=hoje`), `total_lotes_vencidos`, `total_insumos_abaixo_minimo_util`, `total_insumos_sem_saldo_util`, `total_requisicoes_pendentes` — **preservando todas as chaves antigas** (`capital_imobilizado_reais`, `valor_total_imobilizado`, `total_abaixo_minimo`, `total_lotes_criticos`, `lotes_vencendo_7_dias`, `total_movimentacoes_hoje`) por retrocompatibilidade com `test_estoque_fase4.py`.
  2. Em `StockEngineService.registrar_perda_avaria()` (`L422-506`) e `RegistroAvariaView` (`estoque_views.py:244-267`): aceitar parâmetro `tipo_movimentacao` validado em `{SAIDA_AVARIA, SAIDA_VALIDADE, SAIDA_DESCARTE_CONTAMINACAO}` (default `SAIDA_AVARIA`).
  3. Em `MovimentacaoEstoque` (`core/models.py`): adicionar propriedades `sinal_contabil` (`"+"`, `"-"`, `"⇄"`), `is_entrada`, `is_saida`, `classe_cor_texto` e corrigir exibição em `dashboard.html` e `insumo_lotes.html` (incluindo `AJUSTE_INVENTARIO_*` e `TRANSFERENCIA_ENTRE_LOCAIS`).
  4. Criar `StockEngineService.cancelar_inventario(inventario_id, operador, motivo)` e `KitchenRequisitionService.cancelar_requisicao_producao(requisicao_id, operador, motivo)`, ligar `acao == "cancelar"` nas respectivas views + templates, corrigir `cardapios_sem_req` e o crash 500 de inventário duplicado (`estoque_views.py:476-483`).
  5. Eliminar N+1 em `RequisicoesProducaoListView` (`annotate(total_itens=Count("itens"))` no lugar de `{{ req.itens.count }}`).
  6. Criar management command `processar_lotes_vencidos.py` (`--dry-run` e `--baixar-automatico`) marcando lotes expirados como `StatusLote.VENCIDO` e auditando divergência com `Insumo.estoque_atual`.
- **Commit `UPG-10A`:** `fix(estoque): corrige KPIs sanitários, tipos de perda, N+1 e cancelamento de inventário/requisição`

##### Sub-fase `UPG-10B` — Modularização de Views, Cockpit `/estoque/`, Catálogo/Lotes Paginados e Reintegração de Compras
- **Arquivos:** transformar `core/views/estoque_views.py` em pacote `core/views/estoque/` (`__init__.py`, `mixins.py`, `dashboard.py`, `catalogo.py`, `movimentacoes.py`, `requisicoes.py`, `inventario.py`, `cadastros.py`) mantendo re-exports em `core/views/__init__.py` e compatibilidade; `[MODIFY] core/urls.py`, `core/views/admin_views.py`, `core/services/procurement_service.py`, `templates/estoque/_estoque_nav.html`, `templates/estoque/dashboard.html`, `templates/administracao/compras_suprimentos.html`, `templates/administracao/_admin_nav.html`; `[NEW] templates/estoque/_estoque_breadcrumb.html`, `templates/estoque/insumos_list.html`, `templates/estoque/lotes_list.html`.
- **Passos:** executar Fase 1 de `PLANO_REESTRUTURACAO_MODULO_ESTOQUE.md` (§4.1, §4.2, §4.6.1, §5.3): transformar `/estoque/` em Cockpit Executivo (mantendo bloco de busca rápida compatível com `test_estoque_fase4.py:120-137`!), criar `/estoque/insumos/` (paginado 20/pág) e `/estoque/lotes/` (paginado 25/pág), adicionar `Compras` em `_estoque_nav.html` e `_admin_nav.html`, mudar `Procurement*View` de `PermissaoAdminMixin` para `PermissaoEstoqueMixin`, e fazer `ProcurementService.calcular_ordem_compras()` (`procurement_service.py:206`) considerar **apenas saldo válido vigente** (`data_validade__gte=hoje`).
- **Commit `UPG-10B`:** `feat(estoque): redesenha cockpit, pagina catálogo/lotes e reintegra compras`

##### Sub-fase `UPG-10C` — Ações de Lote (Transferência, Quarentena, Baixa em Massa), Livro-Razão CSV e Cadastros Mestres
- **Arquivos:** `[MODIFY] core/models.py`, `[NEW] core/migrations/0011_estoque_fase2.py` (`Insumo.local_armazenamento_padrao`, `InventarioEstoque.modo_cego`, modelo `NotaFiscalEntrada`, índice `idx_lote_local_status_val`), `[MODIFY] core/forms.py`, `core/services/stock_engine_service.py`, `core/urls.py`, `core/views/estoque/*`; `[NEW] templates/estoque/movimentacoes_list.html`, `entradas_list.html`, `avarias_list.html`, `insumo_form.html`, `fornecedores_list.html`, `fornecedor_form.html`, `locais_list.html`, `local_form.html`.
- **Passos:** executar Fase 2 de `PLANO_REESTRUTURACAO_MODULO_ESTOQUE.md`:
  - Expor `POST /estoque/lotes/<pk>/transferir/` (já pronto em `stock_engine_service.py:508-567`), `POST /estoque/lotes/<pk>/quarentena/`, `POST /estoque/lotes/baixa-vencidos/` (com locks ordenados por `(insumo_id, lote_id)`).
  - Criar `/estoque/movimentacoes/` (Livro-Razão Global paginado + filtros + CSV seguro contra Formula Injection), `/estoque/entradas/`, `/estoque/avarias/`.
  - Criar CRUDs operacionais (`InsumoForm`, `FornecedorForm`, `AlmoxarifadoLocalForm`) mantendo `estoque_atual` e `custo_unitario` **somente leitura** na edição de `Insumo`.
  - Se houver registros legados duplicados em `(fornecedor, numero_nota_fiscal)` antes de aplicar `UniqueConstraint` em `NotaFiscalEntrada`, criar data migration segura agrupando-os.
- **Commit `UPG-10C`:** `feat(estoque): expõe transferência, quarentena, baixa em massa, ledger CSV e cadastros`

##### Sub-fase `UPG-10D` — Ergonomia de Formulários, Inventário Cego 2 Etapas e Romaneio de Cozinha
- **Arquivos:** `[MODIFY] core/views/estoque/*`, `core/services/kitchen_requisition_service.py`, `core/urls.py`, `templates/estoque/entrada_nf.html`, `avaria_form.html`, `inventario_list.html`, `inventario_contagem.html`, `requisicoes_list.html`, `requisicao_detail.html`; `[NEW] templates/estoque/requisicao_romaneio_print.html`.
- **Passos:** executar Fase 3 de `PLANO_REESTRUTURACAO_MODULO_ESTOQUE.md`:
  - APIs autocomplete `/api/v1/estoque/insumos/busca/` e `/api/v1/estoque/lotes/busca/`.
  - `entrada_nf.html`: autocomplete de insumo, local padrão e PMP automático (alerta se custo variar > 30%), campo `data_fabricacao`, preservação de estado em erro, anti-duplicidade NF.
  - `avaria_form.html`: seleção em 2 passos (Insumo/Local -> Lote), atalho saldo total, `max` dinâmico, prévia de impacto R$.
  - `inventario_contagem.html`: modo cego real em 2 etapas (`ABERTO -> CONCILIADO -> APROVADO`), input vazio na coleta, busca instantânea client-side, conciliação usando `lote_locked.quantidade_atual`.
  - `requisicao_detail.html` + `/estoque/requisicoes/<pk>/romaneio/`: editar comensais antes da dispensa, links diretos para Compra/Entrada em caso de déficit, e romaneio A4 agrupado por câmara/local.
- **Commit `UPG-10D`:** `feat(estoque): adiciona autocomplete NF-e, inventário cego 2 etapas e romaneio`

#### 3. Verificação Geral do Épico `UPG-10`
```powershell
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run; if ($?) { .venv\Scripts\python.exe manage.py test core.tests.test_estoque_fase1 core.tests.test_estoque_fase3 core.tests.test_estoque_fase4 core.tests.test_estoque_fase5_e2e core.tests.test_ia_fase5 --verbosity=2 }
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.

---

## Onda 3 — Performance, Analytics, Saúde da IA & Governança Institucional

### UPG-11 — Performance SQL, Batch ML Forecasting, Camada de Cache (`CACHES`) e 9 Blocos de Índices Compostos

- **Onda:** 3 | **Prioridade:** P1 | **Impacto:** Muito Alto | **Esforço:** G | **Dependências:** `UPG-06`, `UPG-07`, `UPG-10` | **Exige Migration?** Sim (Índices compostos)

#### 1. Diagnóstico & Evidência no Código Atual
1. **Tempestade de queries no LightGBM em loop (`core/services/demand_forecasting_service.py:77-155, 225-238`):** `extrair_features_turno()` executa **3 queries SQL por turno** (`CalendarioAcademico`, 40 objetos ORM completos de `MetricaConsumoRefeicao` sem `.values_list()`, e 15 registros por proteína) + 1 `DataFrame` de 1 linha. Chamado em loop por:
   - `ProcurementService.calcular_ordem_compras` (`procurement_service.py:132-144`): até `90 dias × 3 turnos` = **180 a 810 queries + até 540 chamadas `.predict()`**;
   - `MenuOptimizationSolver.otimizar` (`menu_optimization_service.py:529-573`): até `31 × 3` = **279 queries**;
   - `treinar_modelo_demanda.py:57-64`: itera por todas as linhas (`727` linhas = **2.181 queries**; 3 anos = ~9.000 queries!).
2. **8 Pontos Confirmados de Queries N+1 / Redundantes:**
   - `analytics_service.py:193` + `dossie_aluno.html:153-154`: falta `"cardapio"` em `select_related("ponto_entrada")` → até **100 queries extras** ao renderizar `{{ log.cardapio }}`; `DossieAlunoDetailView` (`admin_views.py:631`) re-consulta `Estudante.objects.get(pk)` já carregado em `self.object`.
   - `estoque_views.py:296-298` + `requisicoes_list.html:131`: faz `prefetch_related("itens__insumo")`, mas o template chama `{{ req.itens.count }}` (ignora cache do prefetch → **30 queries `COUNT(*)`**). *(Se `UPG-10A` já corrigiu este item, apenas validar no teste).*
   - `estoque_views.py:362-370` + `kitchen_requisition_service.py:202-211`: `RequisicaoProducaoDetailView.get` carrega requisição + itens e `consultar_disponibilidade_requisicao(pk)` re-consulta tudo de novo.
   - `estoque_views.py:412-422` + `insumo_lotes.html:59,140`: `{{ lotes.count }}` e `{{ movimentacoes.count }}` disparam 2 `COUNT(*)` extras imediatamente antes de iterar.
   - `menu_optimization_service.py:673-712` (`salvar_grade_aprovada`): ~14 SQL queries por slot no loop (120 slots = **~1.680 queries**).
   - `procurement_service.py:213`: busca `Insumo.objects.filter(ativo=True)` completo quando bastava buscar `conferencia_estoque.keys() - insumos_map.keys()`.
   - `instagram_menu_service.py:267-283` (`gerar_zip_semana`): chama `gerar_imagem_cardapio_dia()` 7× (**~35 queries**).
   - `consumo_analytics_service.py:125-138` (`backfill_logs_existentes`): faz ~8 queries por `(data, turno)` (~7.200 queries/ano).
3. **Endpoints de Polling e Dashboards Sem Cache:**
   - `LiveMetricsAPIView` (`admin_views.py:150-153`): polling a cada **2,5s** (`dashboard_live.html:240`), executando **5 SQL queries** por aba sem cache.
   - `EstadoPontoAPIView` (`gate_views.py:140-161`): polling a cada **1,2s** (`gate_monitor.js:18`), executando `PontoDeEntrada` + `ConfiguracaoOperacional.get_or_create(pk=1)` sem cache/ETag.
   - `bandex/settings.py` não define `CACHES`.
4. **Índices Compostos Ausentes (`core/models.py`):** 9 modelos com filtros/ordenações quentes sem índice adequado (especificados abaixo).

#### 2. Mapa de Arquivos
- `[NEW] core/cache_utils.py`
- `[MODIFY] bandex/settings.py` (`CACHES`)
- `[MODIFY] core/models.py` (9 blocos de índices compostos)
- `[NEW] core/migrations/0012_indices_performance.py` (via `makemigrations`)
- `[MODIFY] core/signals.py` (invalidação de cache)
- `[MODIFY] core/services/demand_forecasting_service.py`
- `[MODIFY] core/services/procurement_service.py`
- `[MODIFY] core/services/menu_optimization_service.py`
- `[MODIFY] core/services/analytics_service.py`
- `[MODIFY] core/services/instagram_menu_service.py`
- `[MODIFY] core/services/consumo_analytics_service.py`
- `[MODIFY] core/services/kitchen_requisition_service.py`
- `[MODIFY] core/services/stock_engine_service.py`
- `[MODIFY] core/services/gate_service.py`
- `[MODIFY] core/views/gate_views.py`
- `[MODIFY] core/views/admin_views.py`
- `[MODIFY] core/management/commands/treinar_modelo_demanda.py`
- `[NEW] core/tests/test_performance.py`

#### 3. Especificação Técnica Passo a Passo
1. **Configurar `CACHES` em `bandex/settings.py` + `core/cache_utils.py`:**
   ```python
   _REDIS_URL = os.environ.get("REDIS_URL", "").strip()
   if _REDIS_URL and not TESTING:
       CACHES = {
           "default": {
               "BACKEND": "django.core.cache.backends.redis.RedisCache",
               "LOCATION": _REDIS_URL,
               "KEY_PREFIX": "bandex",
           }
       }
   else:
       CACHES = {
           "default": {
               "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
               "LOCATION": "bandex-local-cache",
               "OPTIONS": {"MAX_ENTRIES": 2000},
               "KEY_PREFIX": "bandex",
           }
       }
   ```
   Em `core/cache_utils.py`, implementar helpers tipados:
   - `obter_config_operacional_cacheada() -> ConfiguracaoOperacional` (TTL 60s; invalidada em `post_save` de `ConfiguracaoOperacional`).
   - `chave_metricas_live(hoje)` (TTL 3s; invalidada em `AlterarStatusTurnoAPIView` e ao estornar/registrar acesso se desejado).
   - `chave_kpis_estoque()` (TTL 30s; invalidada em `StockEngineService` e `KitchenRequisitionService` sempre que houver mutação de lote/estoque/inventário).
   - Invalidação do estado do ponto em `GateAccessService._registrar_resultado`.
2. **Batch Forecasting em `DemandForecastingService` (`core/services/demand_forecasting_service.py`):**
   - Criar `extrair_features_lote(cls, slots: list[tuple[date, str, str]]) -> pd.DataFrame`:
     1. Descobrir `[min_date, max_date]` dos slots.
     2. **Query 1:** `CalendarioAcademico.objects.filter(data__range=(min_date, max_date))` em dict `{data: cal}`.
     3. **Query 2:** `MetricaConsumoRefeicao.objects.filter(data_refeicao__lt=max_date).order_by("-data_refeicao").values_list("data_refeicao", "tipo_refeicao", "categoria_proteina_principal", "total_checkins")` (limitado a janela recente suficiente, ex. 365 dias anteriores à `min_date`) carregado em estrutura indexada em memória.
     4. Calcular `media_mesmo_dia_semana_4sem` e `media_historica_prato` em memória para cada slot e devolver `DataFrame` ordenado por `feature_names`.
   - Criar `prever_demanda_lote(cls, slots: list[tuple[date, str, str]]) -> dict[tuple[date, str, str], dict]` executando uma única chamada vetorizada `m_p50.predict(df)` e `m_p85.predict(df)` (ou fallback em bloco).
   - Adotar `prever_demanda_lote` em `ProcurementService.calcular_ordem_compras` (`L132-144`), `MenuOptimizationSolver.otimizar` (`L529-573`) e `extrair_features_lote` em `treinar_modelo_demanda.py` (`L57-64`).
3. **Corrigir todos os N+1 identificados:**
   - `analytics_service.py:193` + `dossie_aluno.html`: incluir `"cardapio"` em `select_related("ponto_entrada", "cardapio")` e aceitar `estudante: Optional[Estudante] = None` em `obter_dossie_aluno(estudante_id, estudante=None)` para `DossieAlunoDetailView` não re-consultar `Estudante`.
   - `kitchen_requisition_service.py:202-211` + `RequisicaoProducaoDetailView`: aceitar instância `requisicao` opcional já pré-carregada com `prefetch_related("itens__insumo")`.
   - `menu_optimization_service.py:673-712` (`salvar_grade_aprovada`): pré-carregar todos os `ComponenteCardapio` referenciados (`pk__in`) e `CardapioRefeicao` existentes no intervalo de datas antes do loop.
   - `procurement_service.py:213`: carregar apenas insumos que faltam (`Insumo.objects.filter(ativo=True).exclude(pk__in=insumos_map.keys())` ou `pk__in=missing_ids`).
   - `instagram_menu_service.py:267-283`: em `gerar_zip_semana`, pré-carregar os 7 dias com 1 query (`data_refeicao__range=(inicio, fim)`) + `select_related`/`prefetch_related` completos e repassar `(almoco, jantar)` para o renderizador.
   - `consumo_analytics_service.py:125-138`: reescrever `backfill_logs_existentes` com `.values("data_referencia", "tipo_refeicao").annotate(...)` único + prefetch dos cardápios + `bulk_create`/`bulk_update`.
4. **Adicionar exatamente estes 9 blocos de Índices Compostos em `core/models.py` (Meta.indexes):**
   - `Estudante`: `Index(fields=["-atualizado_em"], name="idx_est_atualizado_desc")`, `Index(fields=["categoria", "status_elegibilidade", "nome_completo"], name="idx_est_cat_status_nome")`
   - `LogAcessoBandejao`: `Index(fields=["estudante", "-data_hora"], name="idx_log_est_data_desc")`, `Index(fields=["ponto_entrada", "-data_hora"], name="idx_log_ponto_data_desc")`, `Index(fields=["matricula_lida", "-data_hora"], name="idx_log_mat_data_desc")`, `Index(fields=["data_referencia", "acesso_liberado", "codigo_decisao"], name="idx_log_ref_lib_decisao")`
   - `TransacaoFinanceira`: `Index(fields=["tipo", "-criado_em"], name="idx_trx_tipo_data_desc")`, `Index(fields=["estudante", "-criado_em"], name="idx_trx_est_data_desc")`
   - `LoteInsumo`: `Index(fields=["status", "data_validade"], name="idx_lote_status_val")`, `Index(fields=["fornecedor", "numero_nota_fiscal"], name="idx_lote_forn_nf")`, `Index(fields=["chave_acesso_nfe"], name="idx_lote_chave_nfe")` *(garantindo não duplicar `idx_lote_local_status_val` se já criado no `UPG-10C`)*
   - `MetricaConsumoRefeicao`: `Index(fields=["tipo_refeicao", "-data_refeicao"], name="idx_metrica_turno_data_desc")`, `Index(fields=["tipo_refeicao", "categoria_proteina_principal", "-data_refeicao"], name="idx_metrica_turno_prot_data")`
   - `RequisicaoProducao`: `Index(fields=["cardapio", "status"], name="idx_req_cardapio_status")`, `Index(fields=["status", "-data_refeicao", "-criado_em"], name="idx_req_status_data_criado")`
   - `Insumo`: `Index(fields=["ativo", "categoria", "nome"], name="idx_insumo_ativo_cat_nome")`
   - `ComponenteCardapio`: `Index(fields=["ativo", "tipo", "-vezes_utilizado", "nome"], name="idx_comp_ativo_tipo_uso")`
   - `InventarioEstoque`: `Index(fields=["-data_abertura"], name="idx_inv_abertura_desc")`

#### 4. Armadilhas Conhecidas (Pitfalls)
- Verificar nomes dos índices existentes em `core/models.py` (`idx_lote_fefo`, `idx_mov_insumo_data`, `idx_log_est_data_ref_lib`, etc.) para jamais colidir nomes de índice no PostgreSQL (nomes de índice são globais ao schema!).
- Em `backfill_logs_existentes`, respeitar estritamente `estorno__isnull=True` (do `UPG-06`) nos contadores de check-in!
- Ao fazer `bulk_update`/`bulk_create` no Data Mart, manter compatibilidade com parâmetros de intervalo já esperados pelos testes de `test_ia_fase2.py` e `test_ia_fase3.py`.

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_performance.py`)
- `test_prever_demanda_lote_consome_no_maximo_2_queries_para_30_dias`: usar `self.assertNumQueries(2)` (ou `<= 3`) para 90 slots e validar igualdade numérica com `prever_demanda` individual!
- `test_dossie_aluno_sem_n_mais_1_em_logs`: criar 25 logs com cardápios diferentes e validar queries constantes com `assertNumQueries`.
- `test_gerar_zip_semana_sem_query_por_dia`: validar queries fixas com `assertNumQueries`.
- `test_cache_configuracao_operacional_invalida_ao_salvar`: salvar turno e confirmar atualização imediata em `obter_config_operacional_cacheada()`.

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run; if ($?) { .venv\Scripts\python.exe manage.py test core.tests.test_performance core.tests.test_ia_fase1 core.tests.test_ia_fase2 core.tests.test_ia_fase3 --verbosity=2 }
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `perf(db): adiciona batch ML forecasting, camada de cache e índices compostos`

---

### UPG-12 — Analytics Executivo, Painel de Saúde da IA, Portal Inteligente e Dossiê PDF

- **Onda:** 3 | **Prioridade:** P2 | **Impacto:** Alto | **Esforço:** G | **Dependências:** `UPG-02`, `UPG-07`, `UPG-11` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
1. **Contexto desperdiçado no Portal (`core/views/portal_views.py:20-27` vs `templates/portal.html`):** a view já busca `turno_ativo`, `config` e `pontos_entrada`, mas o template não exibe status do RU, alertas de estoque nem resumos por módulo (e ainda repete `pode_catraca`, `pode_central`, `pode_admin` que já vêm de `core/context_processors.py:11-33`).
2. **`top_motivos_bloqueio` invisível (`core/services/analytics_service.py:77-83,142` vs `dashboard_live.html`):** o backend calcula os 5 principais motivos de bloqueio de hoje e devolve no JSON de `/api/v1/administracao/live-metrics/`, mas a tela ignora completamente! Também faltam gráfico de curva horária, tendência dos últimos 7 dias e indicador de acurácia do ML.
3. **Observabilidade nula do Modelo LightGBM (`core/ai_models/metadata.json` + `demand_forecasting_service.py:174-198`):** `metadata.json` guarda `modelo_versao`, `treinado_em`, `total_amostras`, `metricas_validacao` (`mae`, `mape`, `wape`), porém nenhuma tela exibe essas métricas, nem há botão administrativo para retreinar ou consolidar o Data Mart sem SSH.
4. **Desperdício real não editável:** `MetricaConsumoRefeicao.desperdicio_total_kg` (`models.py:515`) recebe sempre o valor sintético `0.035 kg × checkins` (`consumo_analytics_service.py:102-107`) sem formulário de entrada real pela equipe da cozinha.
5. **Dossiê do aluno sem extrato financeiro nem PDF e truncado em `[:100]` (`analytics_service.py:193` + `dossie_aluno.html`).**
6. **Super-Log sem presets rápidos de data nem KPIs resumidos do filtro (`super_log.html`).**

#### 2. Mapa de Arquivos
- `[NEW] templates/administracao/ia_saude.html`
- `[NEW] core/services/report_pdf_service.py`
- `[NEW] core/tests/test_analytics_avancado.py`
- `[MODIFY] core/views/portal_views.py`
- `[MODIFY] templates/portal.html`
- `[MODIFY] core/services/analytics_service.py`
- `[MODIFY] core/services/demand_forecasting_service.py`
- `[MODIFY] core/management/commands/treinar_modelo_demanda.py`
- `[MODIFY] core/views/admin_views.py`
- `[MODIFY] core/views/__init__.py`
- `[MODIFY] core/urls.py`
- `[MODIFY] templates/administracao/_admin_nav.html`
- `[MODIFY] templates/administracao/dashboard_live.html`
- `[MODIFY] templates/administracao/dossie_aluno.html`
- `[MODIFY] templates/administracao/super_log.html`

#### 3. Especificação Técnica Passo a Passo
1. **Portal Inteligente (`core/views/portal_views.py` + `templates/portal.html`):**
   - Remover atribuições redundantes `pode_catraca`/`pode_central`/`pode_admin` (mantidas pelo context processor).
   - Adicionar banner no topo exibindo turno aberto no momento (ou Fechado / Bloqueio de Emergência) e pontos ativos (`pontos_entrada.count()`).
   - Injetar resumos leves por permissão: check-ins de hoje (Catraca), recargas de hoje (Central), cardápio de hoje ou aviso "Cardápio de hoje não planejado" (Cardápios), lotes vencidos/itens críticos (Estoque), tentativas bloqueadas hoje (Administração).
2. **Dashboard Live 2.0 (`analytics_service.py` + `dashboard_live.html`):**
   - Estender `obter_metricas_tempo_real()` com:
     - `curva_horaria`: `logs_hoje.annotate(hora=TruncHour("data_hora")).values("hora").annotate(liberadas=Count("id", filter=Q(acesso_liberado=True)), bloqueadas=Count("id", filter=Q(acesso_liberado=False))).order_by("hora")` (lembrar filtro `estorno__isnull=True` para liberadas).
     - `tendencia_7_dias`: últimos 7 dias de `MetricaConsumoRefeicao` somando `total_pagantes`, `total_bolsistas`, `desperdicio_total_kg`.
     - `previsao_turno_atual`: se houver turno ativo, retornar `P50` e `P85` previstos para comparar ao vivo com `por_turno`.
   - Em `dashboard_live.html`: renderizar card **"Principais Motivos de Bloqueio Hoje"** (lendo `dados.top_motivos_bloqueio`!), 2 novos gráficos Chart.js (*Fluxo por Hora* e *Tendência 7 Dias*), filtro rápido `"Somente Bloqueados"` no feed ao vivo + empty state quando vazio.
3. **Painel de Saúde da IA & Registro de Desperdício (`/administracao/ia-saude/`):**
   - Extrair função de treino de `treinar_modelo_demanda.py` para `DemandForecastingService.treinar_modelo()` protegido por lock no cache (`cache.add("bandex:ml:training_lock", 1, timeout=300)`) e cooldown de 5 min — crítico para não estourar os 512 MB de RAM do Render Free se clicado 2× seguidas!
   - Adicionar `DemandForecastingService.obter_status_modelo() -> dict` lendo `metadata.json`, verificando integridade SHA-256 real em disco e contando novos registros no `MetricaConsumoRefeicao` desde `treinado_em`.
   - Criar `IASaudeDashboardView(PermissaoAdminMixin)` + ações POST `"consolidar"` (últimos 7 dias ou backfill), `"retreinar"`, e atualização de `desperdicio_total_kg` real nos últimos 14 turnos. Linkar em `_admin_nav.html`.
4. **Dossiê Completo + Extrato Financeiro + PDF (`analytics_service.py`, `report_pdf_service.py`, `dossie_aluno.html`, `admin_views.py`):**
   - Incluir em `obter_dossie_aluno()` `total_recarregado`, `total_debitado`, `total_estornado`, lista de `transacoes` (paginada ou últimas 50) e paginar `historico_logs` (25/pág com `_pagination.html`, removendo corte `[:100]`).
   - Criar `DossieAlunoPDFView(PermissaoAdminMixin, View)` em `GET /administracao/alunos/<int:pk>/pdf/` gerando PDF limpo via `reportlab` em `core/services/report_pdf_service.py` (cabeçalho institucional, dados do aluno, KPIs nutricionais/acesso, resumo financeiro e últimas movimentações).
5. **Super-Log 2.0 (`SuperLogAuditoriaView` + `super_log.html`):** adicionar filtro por `PontoDeEntrada`, presets de data JS/links (`Hoje`, `Ontem`, `Últimos 7 dias`, `Este Mês`), botão `"Limpar Filtros"` e faixa de KPIs resumindo o recorte filtrado (`total_eventos`, `% liberados`, `total debitado R$`).

#### 4. Armadilhas Conhecidas (Pitfalls)
- Em `TruncHour("data_hora")`, verificar que o fuso `America/Sao_Paulo` está aplicado (Django usa `TIME_ZONE` no SQL do Postgres; em SQLite, testar com `USE_TZ=True` e validar formato de saída antes de serializar JSON!).
- Nunca rodar retreinamento LightGBM em memória sem limpar `_modelo_carregado = None` sob `_MODELO_LOCK` depois de atualizar os arquivos `.txt` e `metadata.json`.
- Em `DossieAlunoPDFView`, definir `Content-Disposition: attachment; filename="dossie_<matricula>.pdf"` sanitizado.

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_analytics_avancado.py`)
- `test_live_metrics_retorna_curva_horaria_e_tendencia_7_dias`
- `test_dossie_pdf_retorna_application_pdf_valido_com_magic_bytes`: verificar `resp.content.startswith(b"%PDF")`.
- `test_ia_saude_atualiza_desperdicio_real_e_respeita_lock_retreinamento`
- `test_portal_exibe_turno_ativo_sem_quebrar_permissoes`

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py test core.tests.test_analytics_avancado core.tests.test_views --verbosity=2
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(analytics): turbina portal, dashboard live com curvas, saúde da IA e PDF`

---

### UPG-13 — Governança Institucional: Tarifas Configuráveis e Trilha de Auditoria Administrativa Imutável (`AuditEvent`)

- **Onda:** 3 | **Prioridade:** P2 | **Impacto:** Alto | **Esforço:** M | **Dependências:** `UPG-01`, `UPG-11` | **Exige Migration?** Sim (`ConfiguracaoOperacional`, `AuditEvent`)

#### 1. Diagnóstico & Evidência no Código Atual
1. **Tarifas congeladas em código (`core/constants.py:5-7`):** `PRECO_CAFE = Decimal("0.70")`, `PRECO_ALMOCO = Decimal("1.45")`, `PRECO_JANTAR = Decimal("1.45")`, além de valores duplicados hardcoded em `dashboard_live.html:44,51,58`, `operador.html:19-21` e `monitor_estudante.html:29-31`. Alterar um centavo na tarifa do RU exige deploy de código!
2. **Sem log imutável para mudanças administrativas críticas:** conceder `BOLSISTA`/`ALOJADO` (refeições gratuitas), promover um usuário a `pode_acessar_admin=True`, alterar turnos ou alterar elegibilidade não registra quem fez, quando e qual era o estado anterior (`LogAcessoBandejao`, `TransacaoFinanceira` e `MovimentacaoEstoque` cobrem apenas operação diária, não governança).

#### 2. Mapa de Arquivos
- `[MODIFY] core/models.py` (`ConfiguracaoOperacional` + novo `AuditEvent(ImmutableLedgerModel)`)
- `[NEW] core/migrations/0013_tarifas_e_audit_event.py` (via `makemigrations`)
- `[NEW] core/services/audit_service.py`
- `[NEW] templates/administracao/auditoria_governanca.html`
- `[NEW] templates/administracao/tarifas_config.html`
- `[NEW] core/tests/test_governance_audit.py`
- `[MODIFY] core/services/gate_service.py`
- `[MODIFY] core/context_processors.py`
- `[MODIFY] core/views/central_views.py`
- `[MODIFY] core/views/admin_views.py`
- `[MODIFY] core/views/__init__.py`
- `[MODIFY] core/urls.py`
- `[MODIFY] templates/administracao/_admin_nav.html`
- `[MODIFY] templates/administracao/dashboard_live.html`
- `[MODIFY] templates/portaria/operador.html`
- `[MODIFY] templates/portaria/monitor_estudante.html`

#### 3. Especificação Técnica Passo a Passo
1. **Tarifas em `ConfiguracaoOperacional` (`core/models.py:230-264`):**
   - Adicionar `preco_cafe`, `preco_almoco`, `preco_jantar` (`DecimalField(max_digits=6, decimal_places=2, validators=[MinValueValidator(Decimal("0.00"))])`, com defaults vindos de `PRECO_CAFE`, `PRECO_ALMOCO`, `PRECO_JANTAR`), e `CheckConstraint(condition=Q(preco_cafe__gte=0) & Q(preco_almoco__gte=0) & Q(preco_jantar__gte=0), name="chk_config_tarifas_nao_negativas")`.
   - Em `GateAccessService.obter_preco_refeicao(tipo_refeicao: str, config: Optional[ConfiguracaoOperacional] = None) -> Decimal`: ler de `config` (ou `obter_config_operacional_cacheada()`), preservando fallback para `core/constants.py`. Note que `LogAcessoBandejao.valor_debitado` já grava o snapshot histórico no momento da passagem!
   - Em `core/context_processors.py`: expor `tarifas_ru` (`{"CAFE": ..., "ALMOCO": ..., "JANTAR": ...}`) obtido via cache. Substituir os preços hardcoded nos 3 templates (`dashboard_live.html`, `operador.html`, `monitor_estudante.html`).
2. **Modelo Imutável `AuditEvent(ImmutableLedgerModel)` (`core/models.py`):**
   ```python
   class AuditEvent(ImmutableLedgerModel):
       objects = _ImmutableLedgerManager()
       ator = models.ForeignKey(
           settings.AUTH_USER_MODEL,
           on_delete=models.SET_NULL,
           null=True,
           blank=True,
           related_name="eventos_auditoria",
       )
       acao = models.CharField(max_length=60, db_index=True)
       entidade = models.CharField(max_length=60, db_index=True)
       entidade_id = models.CharField(max_length=60, blank=True, default="")
       dados_antes = models.JSONField(default=dict, blank=True)
       dados_depois = models.JSONField(default=dict, blank=True)
       ip_origem = models.GenericIPAddressField(null=True, blank=True)
       observacao = models.CharField(max_length=255, blank=True, default="")
       criado_em = models.DateTimeField(auto_now_add=True, db_index=True)
   ```
3. **Criar `core/services/audit_service.py`:**
   - `AuditService.registrar(request_ou_usuario, acao, entidade, entidade_id="", antes=None, depois=None, observacao="")`: extrai `ip_origem` (respeitando `SECURE_PROXY_SSL_HEADER`) e grava `AuditEvent` sem nunca gravar hashes de senha!
   - Instrumentar os 5 fluxos críticos:
     1. Alteração de estudante (`EstudanteUpdateView` e ação em lote) quando `categoria`, `status_elegibilidade` ou flags de troca mudarem;
     2. Criação/edição de funcionário (`FuncionarioCreateView`/`UpdateView`) registrando permissões `pode_acessar_*` (sem senhas!);
     3. Troca de turno / bloqueio de emergência (`AlterarStatusTurnoAPIView`);
     4. Alteração de tarifas (`TarifasConfigView`);
     5. Estornos financeiros (`UPG-07`) e de catraca (`UPG-06`).
4. **Views e Telas (`/administracao/tarifas/` e `/administracao/auditoria/`):** ambas com `PermissaoAdminMixin` (`auditoria_governanca.html` paginada com filtros por `acao`, `ator` e período, e link em `_admin_nav.html`).

#### 4. Armadilhas Conhecidas (Pitfalls)
- Nunca incluir `password`, `nova_senha` ou `secret` em `dados_antes`/`dados_depois` do `AuditEvent`! Filtrar explicitamente apenas os campos de negócio permitidos.
- Verificar em `core/tests/test_gate_rules.py` e `test_credits.py` se algum teste compara diretamente `PRECO_ALMOCO`; como os defaults da migration são `0.70` / `1.45`, todos os testes existentes continuam idênticos.

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_governance_audit.py`)
- `test_tarifa_dinamica_altera_debito_catraca_sem_afetar_historico_passado`
- `test_audit_event_herda_imutabilidade_e_bloqueia_update_delete`
- `test_mudanca_categoria_estudante_e_permissao_funcionario_geram_audit_event_sem_senha`

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run; if ($?) { .venv\Scripts\python.exe manage.py test core.tests.test_governance_audit core.tests.test_gate_rules core.tests.test_security_audit --verbosity=2 }
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(governanca): adiciona tarifas dinâmicas e trilha imutável AuditEvent`

---

## Onda 4 — Frontend Profissional (Tailwind/CSP), Acessibilidade & DevOps Contínuo

### UPG-14 — Tailwind CSS Compilado Local (`bandex.css`), Vendor JS Local (Alpine CSP + Chart.js) e CSP Estrito Django 6.1

- **Onda:** 4 | **Prioridade:** P1 | **Impacto:** Alto | **Esforço:** GG | **Dependências:** `UPG-02`, `UPG-03`, `UPG-09`, `UPG-12`, `UPG-13` (executar após estabilizar os templates) | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
| Categoria Bloqueadora de CSP / Offline | Qtd | Localizações Exatas |
| :--- | :-: | :--- |
| **Tailwind Play CDN + config inline** | **2** | `templates/base.html:12-29`, `templates/portaria/monitor_estudante.html:8-11` |
| **Outras CDNs externas** | **4** | Google Fonts (`base.html:10`, `monitor_estudante.html:14` `@import`), Alpine.js 3.14.9 (`base.html:31`), Chart.js 4.4.8 (`dashboard_live.html:6`) |
| **Blocos `<script>` inline (~1.520 linhas)** | **12** | `base.html:13-29`, `monitor_estudante.html:9-11` e `68-71`, `operador.html:93-95`, `central/index.html:391-548`, `central/form_estudante.html:189-261`, `estoque/entrada_nf.html:201-243`, `administracao/dashboard_live.html:255-391`, `administracao/instagram_generator.html:320-356`, `administracao/compras_suprimentos.html:300-591`, `administracao/otimizador_cardapio_ia.html:398-788`, `administracao/cardapio_cadastrar.html:872-1245` |
| **Handlers `on*=` restantes pós `UPG-02`/`03`** | **25** | `compras_suprimentos.html:64,71,78,86,163,170,254,260,269,473` (10), `otimizador_cardapio_ia.html:57,64,71,79,267,275,335,342,363,381,388,583,594,605` (14), `cartao_qr.html:13` (`onclick="window.print()"`), `form_estudante.html:47` (`onchange="carregarFotoArquivo(this)"`) *(13 de tema saíram no `UPG-02`; 1 `confirm` saiu no `UPG-03`)* |
| **Blocos `<style>` inline** | **3** | `base.html:34-37`, `monitor_estudante.html:13-17`, `cartao_qr.html:132-189` |
| **`style="..."` / `:style` inline** | **7** | Estáticos `style="display: none;"`: `cardapio_cadastrar.html:101,707,781`, `instagram_generator.html:98`; Dinâmicos `:style`: `dashboard_live.html:166,176,186` |

O Tailwind Play CDN injeta ~350 KB de compilador JS em runtime a cada carga de página, exige `'unsafe-inline'`/`'unsafe-eval'` e impede operação do RU em intranet sem internet externa.

#### 2. Mapa de Arquivos
- `[NEW] tailwind.config.js`
- `[NEW] static/css/input.css`
- `[NEW] static/css/bandex.css` (compilado + minificado; substitui placeholder `static/css/.gitkeep` como diretório ativo)
- `[NEW] static/js/vendor/alpine-csp.min.js` (`@alpinejs/csp@3.14.9`)
- `[NEW] static/js/vendor/chart.umd.min.js` (`4.4.8`)
- `[NEW] static/fonts/` (`.woff2` Inter + JetBrains Mono opcionais para intranet)
- `[NEW] static/js/pages/*.js` (1 módulo por página com script extraído)
- `[MODIFY] Dockerfile`, `bandex/settings.py`, `templates/base.html`, `templates/portaria/monitor_estudante.html`, `templates/portaria/operador.html`, `templates/central/index.html`, `templates/central/form_estudante.html`, `templates/central/cartao_qr.html`, `templates/estoque/entrada_nf.html`, `templates/administracao/dashboard_live.html`, `templates/administracao/instagram_generator.html`, `templates/administracao/compras_suprimentos.html`, `templates/administracao/otimizador_cardapio_ia.html`, `templates/administracao/cardapio_cadastrar.html`
- `[MODIFY] core/tests/test_security_audit.py` (ou `test_ui_standards.py`)

#### 3. Especificação Técnica Passo a Passo
1. **Tailwind Standalone CLI (Zero Node.js):**
   - Criar `tailwind.config.js`:
     ```js
     module.exports = {
       darkMode: 'class',
       content: [
         './templates/**/*.html',
         './static/js/**/*.js',
         './core/forms.py',
       ],
       theme: {
         extend: {
           colors: {
             brand: { 50: '#ecfdf5', 500: '#10b981', 600: '#059669', 700: '#047857' }
           }
         }
       },
     }
     ```
     **Crítico:** incluir `'./core/forms.py'` e `'./static/js/**/*.js'` no `content` para não purgar classes de widgets Django nem classes dinâmicas de `gate_operator.js`/`gate_monitor.js`!
   - Migrar todas as regras de `<style>` (`[x-cloak]`, `font-family`, CSS `@media print` 80mm de `cartao_qr.html:132-189`) para `static/css/input.css` e compilar `static/css/bandex.css` (`--minify`).
   - Substituir Play CDN em `base.html:12-29` e `monitor_estudante.html:8-11` por `<link rel="stylesheet" href="{% static 'css/bandex.css' %}">`.
   - No `Dockerfile`, copiar `static/` antes de `collectstatic` (o CSS já compilado no repo evita baixar binário externo em CI restrito, mas documentar comando de rebuild no `README.md`).
2. **Self-host Vendor JS + Alpine CSP (`@alpinejs/csp`):**
   - Baixar `@alpinejs/csp@3.14.9` e `chart.js@4.4.8` UMD para `static/js/vendor/`.
   - **Atenção ao Alpine CSP:** o build `@alpinejs/csp` NÃO usa `eval()`/`new Function()`. Expressões inline complexas (ternários aninhados, `.toFixed(2)`, `||`) devem ser encapsuladas em métodos/getters simples dentro de `Alpine.data(...)` nos arquivos `static/js/pages/*.js`.
3. **Extração total de JS/CSS inline e `on*=` handlers:**
   - Passar valores iniciais do Django via `<script type="application/json">` (`|json_script`) ou atributos `data-*`.
   - Mover os scripts das 10 telas restantes para `static/js/pages/` e trocar todos os `on*=` por `addEventListener` / delegação (`data-action="..."`).
   - Trocar os 4 `style="display: none;"` por `x-cloak` e os 3 `:style="width: ..."` (`dashboard_live.html:130,140,150`) por `<progress>` estilizado ou gráfico Chart.js horizontal.
4. **Ativar `ContentSecurityPolicyMiddleware` nativo do Django 6.1 (`bandex/settings.py`):**
   - Confirmado disponível no Django 6.1.2 (`django.middleware.csp.ContentSecurityPolicyMiddleware` + `django.utils.csp.CSP` + `SECURE_CSP`):
     ```python
     from django.utils.csp import CSP

     MIDDLEWARE = [
         "django.middleware.security.SecurityMiddleware",
         ...,
         "django.middleware.csp.ContentSecurityPolicyMiddleware",
     ]
     SECURE_CSP = {
         "default-src": [CSP.SELF],
         "script-src": [CSP.SELF],
         "style-src": [CSP.SELF],
         "img-src": [CSP.SELF, "data:"],
         "font-src": [CSP.SELF],
         "connect-src": [CSP.SELF],
         "frame-ancestors": [CSP.NONE],
         "object-src": [CSP.NONE],
         "base-uri": [CSP.SELF],
     }
     ```

#### 4. Armadilhas Conhecidas (Pitfalls)
- Não colocar classes CSS dinâmicas interpoladas em JS (ex: `` `bg-${cor}-500` ``) sem safelist em `tailwind.config.js`, ou sempre retornar a classe completa literal (`'bg-emerald-500'`).
- Manter `<script id="..." type="application/json">` do `|json_script` — tags `type="application/json"` **não** executam código e não são bloqueadas por `script-src 'self'`.
- Testar manualmente todas as expressões Alpine (`central/index.html`, `dashboard_live.html`, `entrada_nf.html`) após trocar para `@alpinejs/csp` para garantir ausência de erros no console.

#### 5. Testes Automatizados Obrigatórios
- `test_templates_sem_cdn_ou_script_inline_ou_handlers`: verifica 0 matches de `cdn.tailwindcss.com`, `cdn.jsdelivr.net`, `<script` sem `src=` (exceto `type="application/json"`), e `\son(click|change|submit|input|keydown)=` em `templates/`.
- `test_header_content_security_policy_presente`: `GET /login/` devolve header `Content-Security-Policy` contendo `script-src 'self'` sem `'unsafe-eval'`.

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py collectstatic --noinput --clear; if ($?) { .venv\Scripts\python.exe manage.py test core.tests.test_security_audit core.tests.test_ui_standards core.tests.test_deploy_render --verbosity=2 }
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `build(csp): compila Tailwind CSS local, internaliza Alpine CSP e ativa CSP`

---

### UPG-15 — Varredura Completa de Acessibilidade (WCAG AA) e Polimento Visual / Mobile

- **Onda:** 4 | **Prioridade:** P2 | **Impacto:** Alto | **Esforço:** G | **Dependências:** `UPG-02`, `UPG-03`, `UPG-14` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
1. **69 `<label>` sem `for=` em 12 templates** (quebra leitores de tela e clique-para-focar):
   - `templates/administracao/analise_alunos.html`: **2** (`L36, 46`)
   - `templates/administracao/cardapio_cadastrar.html`: **16** (`L179, 198, 241, 289, 337, 448, 503, 568, 621, 718, 729, 746, 759, 799, 812, 824`)
   - `templates/administracao/compras_suprimentos.html`: **4** (`L89, 102, 115, 130`)
   - `templates/administracao/funcionario_form.html`: **4** (`L56, 63, 67, 78`)
   - `templates/administracao/otimizador_cardapio_ia.html`: **9** (`L83, 97, 111, 127, 152, 167, 182, 196, 369`)
   - `templates/administracao/ponto_form.html`: **2** (`L50, 56`)
   - `templates/administracao/super_log.html`: **5** (`L36, 41, 46, 51, 61`)
   - `templates/cardapios/componente_form.html`: **4** (`L53, 62, 74, 83`)
   - `templates/central/form_estudante.html`: **6** (`L57, 65, 75, 82, 95, 102`)
   - `templates/estoque/avaria_form.html`: **4** (`L38, 57, 65, 81`)
   - `templates/estoque/entrada_nf.html`: **11** (`L39, 51, 58, 65, 72, 112, 125, 137, 147, 155, 163`)
   - `templates/estoque/inventario_list.html`: **2** (`L107, 119`)
2. **12 Inputs sem `<label>` e sem `aria-label`:** `central/index.html:33, 68, 77, 86`; `estoque/dashboard.html:106, 109, 116`; `requisicoes_list.html:70, 77`; `inventario_contagem.html:101`; `compras_suprimentos.html:251, 258, 463`.
3. **5 `<img>` sem atributo `alt`:** `analise_alunos.html:82`, `dossie_aluno.html:30`, `central/form_estudante.html:28, 30, 164`.
4. **Botões só-ícone e sub-navs sem semântica:** `#btn-close-camera` (`form_estudante.html:155`), botão fechar alerta (`cardapio_cadastrar.html:106`, `instagram_generator.html:103`), botão deletar preset (`cardapio_cadastrar.html:149-156`), 8 botões `✕` de remover item (`cardapio_cadastrar.html:253, 301, 349, 402, 465, 520, 584, 637`), setas `&larr;`/`&rarr;` (`instagram_generator.html:51, 64`), e sub-navs `_admin_nav.html`/`_estoque_nav.html`/`_cardapios_nav.html` usando `<div>` em vez de `<nav aria-label="...">` com `aria-current="page"`.
5. **5 Modais sem Focus Trap (e 2 sem `role="dialog"` / `aria-modal`):** `form_estudante.html:151` (sem `role="dialog"`/`aria-modal`), `estoque/inventario_list.html:95` (sem `role="dialog"`, `aria-modal` nem Escape), `otimizador_cardapio_ia.html:354`, `cardapio_cadastrar.html:707` e `781`.
6. **Falta de Skip-link, `aria-live`, Loading Skeletons e Empty States:** `dashboard_live.html` pisca zeros antes do primeiro fetch; `operador.html` (`#operator-result` L68 e `#history-list` L84) e `monitor_estudante.html` (`#screen-active` L64) sem `aria-live="assertive"`; `instagram_generator.html:161` sem skeleton enquanto Pillow gera `1080x1350`.

#### 2. Mapa de Arquivos
- `[NEW] core/tests/test_a11y.py`
- `[MODIFY] static/js/bandex_ui.js` (helper `BandexUI.trapFocus(modalEl)`)
- `[MODIFY] templates/base.html` (skip link + `id="main-content"`)
- `[MODIFY] templates/administracao/_admin_nav.html`, `templates/estoque/_estoque_nav.html`, `templates/cardapios/_cardapios_nav.html`
- `[MODIFY]` todos os 12 templates com `<label>` órfãos + `central/index.html`, `dossie_aluno.html`, `operador.html`, `monitor_estudante.html`, `seletor_ponto.html`, `login.html`, `requisicoes_list.html`, `inventario_contagem.html`

#### 3. Especificação Técnica Passo a Passo
1. **Skip-link & Landmarks (`base.html` + sub-navs):**
   - Adicionar `<a href="#main-content" class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[70] focus:px-4 focus:py-2 focus:rounded-xl focus:bg-zinc-900 focus:text-white">Pular para o conteúdo principal</a>` antes da navbar e `<main id="main-content" ...>`.
   - Trocar o container `<div>` das sub-navs (`_admin_nav.html`, `_estoque_nav.html`, `_cardapios_nav.html`) por `<nav aria-label="...">` e adicionar `aria-current="page"` no link ativo.
   - Envolver emojis decorativos de botões com `<span aria-hidden="true">...</span>`.
2. **Associar todos os 69 `<label for="...">` e 12 inputs sem label:** usar `{{ field.id_for_label }}` em forms Django e `:for` / `id` consistentes (`:id="\`item-${index}-qtd\`"`) dentro de loops `x-for` (Alpine.js), além de `<label class="sr-only">` ou `aria-label` nos campos de busca/tabela.
3. **Corrigir 5 `<img>` sem `alt`:** atribuir `alt="Foto de {{ est.nome_completo }}"` (ou `alt="Pré-visualização da foto do estudante"` no preview).
4. **Completar ARIA & Focus Trap em todos os 5 modais:** adicionar `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, fechamento com `Escape` e `BandexUI.trapFocus()` em `#camera-modal`, modal de abertura de inventário, modal de troca de prato IA, e modais de prato/modelo personalizado.
5. **Live Regions, Skeletons & Empty States:**
   - `aria-live="assertive"` em `#operator-result` (`operador.html:68`) e `#screen-active` (`monitor_estudante.html:64`); `aria-live="polite"` em alertas de recarga (`central/index.html:104-105`) e blocos de erro de formulário (`login.html:35`, `cardapio_cadastrar.html:674`).
   - Skeleton `animate-pulse` em `dashboard_live.html` (`carregandoInicial`), `central/index.html` (`buscando`) e `instagram_generator.html` (enquanto preview PNG carrega), mais estado vazio padronizado em `#history-list`, `seletor_ponto.html`, `funcionarios_list.html` e `pontos_list.html`.

#### 4. Armadilhas Conhecidas (Pitfalls)
- Em templates Alpine com `<template x-for="(item, index) in itens">`, `for="..."` e `id="..."` dinâmicos devem usar `:for` / `:id` para manter IDs únicos no DOM quando houver múltiplas linhas.
- Verificar se nenhuma alteração de markup quebrou seletores `#id` usados nos arquivos `static/js/pages/*.js` do `UPG-14` (`#btn-retake`, `#btn-close-camera`, `#qr-form`, `#operator-result`, etc.).

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_a11y.py`)
- Usar `html.parser.HTMLParser` do Python stdlib em GET autenticado das páginas principais (`/`, `/central/`, `/central/estudante/novo/`, `/portaria/`, `/cardapios/`, `/cardapios/novo/`, `/cardapios/componentes/`, `/estoque/`, `/administracao/`, `/administracao/alunos/`, `/administracao/super-log/`):
  - Zero `<img>` sem atributo `alt`.
  - Zero `<label>` não-aninhado sem atributo `for=` válido apontando para um `id=` existente (fora de `<template x-for>`).
  - Skip-link `#main-content` e `<main id="main-content">` presentes em toda página baseada em `base.html`.

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py test core.tests.test_a11y core.tests.test_ui_standards --verbosity=2
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `feat(a11y): associa 69 labels, adiciona ARIA em modais, alt, live regions e skeletons`

---

### UPG-16 — Observabilidade (`LOGGING`), Rate Limiting em `/login/` e Storage S3/R2 + Mídia Protegida (LGPD)

- **Onda:** 4 | **Prioridade:** P1 | **Impacto:** Crítico em Prod | **Esforço:** M | **Dependências:** `UPG-01`, `UPG-11` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
1. **Silêncio de logs de auditoria em produção (`bandex/settings.py:1-249`):** `bandex/settings.py` NÃO define `LOGGING`. Várias views/serviços chamam `logger.info(...)` para registrar eventos críticos (`admin_views.py:702-709`, `stock_engine_service.py`), mas sob `DEBUG=False` no Render a configuração padrão do Django descarta todos os registros `INFO` do namespace `core`.
2. **Sem rate-limiting em autenticação (`core/urls.py:9`, `bandex/urls.py:21`):** `/login/` e `/admin/login/` permitem tentativas ilimitadas de força bruta sem HTTP 429 nem alerta de segurança.
3. **Perda permanente de fotos no Render Free + exposição pública sem login (`bandex/settings.py:172-186`, `bandex/urls.py:28-31`, `render.yaml:7-37`):** o disco do container no Render Free é efêmero (todo deploy/sleep apaga `/app/media/estudantes/fotos/*.jpg`), e quando `SERVE_MEDIA=True`, `bandex/urls.py:29-31` serve `/media/` usando `django.views.static.serve` público sem exigir autenticação!

#### 2. Mapa de Arquivos
- `[NEW] core/middleware.py` (`RequestIDMiddleware` + `LoginThrottleMiddleware` ou `RateLimitedLoginView`)
- `[NEW] core/views/media_views.py` (`ProtectedMediaView`)
- `[NEW] core/tests/test_ops_security.py`
- `[MODIFY] requirements.txt` (`django-storages[s3]>=1.14.0`, `boto3>=1.35.0`)
- `[MODIFY] bandex/settings.py` (`LOGGING`, `RequestIDMiddleware`, `STORAGES` S3/R2 condicional, `ADMIN_URL`)
- `[MODIFY] bandex/urls.py` (substituir `serve` público por `ProtectedMediaView` + `DJANGO_ADMIN_URL` + rate-limit `/admin/login/`)
- `[MODIFY] core/urls.py` (`RateLimitedLoginView`)
- `[MODIFY] core/views/gate_views.py` (token HMAC assinado por `TimestampSigner` em `foto_url` no `_sanitizar_payload_visor`)
- `[MODIFY] render.yaml`, `README.md`

#### 3. Especificação Técnica Passo a Passo
1. **`RequestIDMiddleware` + `LOGGING` estruturado em `bandex/settings.py`:**
   - `core/middleware.py`: gera/propaga `X-Request-ID` via `contextvars.ContextVar`, injeta nos logs por `logging.Filter`, e devolve `X-Request-ID` no header da resposta.
   - `bandex/settings.py`: configurar `LOGGING` gravando em `logging.StreamHandler` (`sys.stdout`), nível controlável por `DJANGO_LOG_LEVEL` (default `INFO`), formatador incluindo `[%(asctime)s] %(levelname)s [%(request_id)s] %(name)s: %(message)s`, loggers explícitos para `core`, `django.request`, `django.security`.
2. **Rate Limiting em Login (`/login/` e `/admin/login/`):**
   - Extrair IP real com segurança: só ler `HTTP_X_FORWARDED_FOR` (primeiro IP à esquerda) quando `SECURE_PROXY_SSL_HEADER` estiver configurado (evita spoofing em rede local).
   - `RateLimitedLoginView(auth_views.LoginView)`: usando `django.core.cache`, limitar a **5 falhas por 15 min** na chave `(ip, username_lower)` e **20 tentativas por 15 min** por `ip`. Ao exceder, retornar HTTP `429 Too Many Requests` renderizando `auth/login.html` com aviso claro e registrar `logging.getLogger("django.security").warning(...)`. Ao autenticar com sucesso, limpar o contador `(ip, username_lower)`.
   - Aplicar o mesmo limite no POST de `/admin/login/` (via middleware pequeno checando rota admin login) e tornar caminho do admin configurável via `DJANGO_ADMIN_URL = os.environ.get("DJANGO_ADMIN_URL", "admin/")` (preservando `"admin/"` como default para não quebrar testes).
3. **Storage Persistente S3/Cloudflare R2 Condicional + Proteção LGPD Local:**
   - Em `bandex/settings.py`: se `AWS_STORAGE_BUCKET_NAME` estiver definido em env, configurar `STORAGES["default"]` para `storages.backends.s3.S3Storage` com `AWS_S3_ENDPOINT_URL`, `AWS_DEFAULT_ACL = None`, `AWS_QUERYSTRING_AUTH = True`, `AWS_QUERYSTRING_EXPIRE = 300`, `AWS_S3_FILE_OVERWRITE = False` (suporte direto a Cloudflare R2, AWS S3 e Supabase Storage).
   - Quando em modo disco local (`SERVE_MEDIA=True`, sem S3): substituir `django.views.static.serve` público em `bandex/urls.py:29-31` por `ProtectedMediaView`:
     - Permite acesso autenticado para `funcionario_pode_catraca` / `pode_central` / `pode_admin` / `is_superuser`.
     - Ou permite acesso ao visor público da catraca mediante query `?token=<TimestampSigner>` válido por 60s para o exato `path` solicitado (`signing.TimestampSigner(salt="bandex-media").unsign(token, max_age=60) == path`). Em `gate_views._sanitizar_payload_visor` (`L27-57`), assinar `foto_url` automaticamente com esse token!
     - Rejeitar path traversal (`../`), devolvendo `403`/`404`.
   - Documentar variáveis `AWS_*`, `REDIS_URL`, `DJANGO_LOG_LEVEL` no `render.yaml` (`sync: false`) e no `README.md`.

#### 4. Armadilhas Conhecidas (Pitfalls)
- Em `TESTING = "test" in sys.argv`, verificar se testes em `test_views.py` / `test_security_audit.py` fazem 6+ logins seguidos no mesmo teste: usar chave isolada `(ip, username)` e limpar/resetar cache no `setUp()` de testes existentes se algum disparar múltiplas falhas seguidas no mesmo usuário.
- No `ProtectedMediaView`, usar `django.utils._os.safe_join(settings.MEDIA_ROOT, path)` antes de abrir o arquivo.

#### 5. Testes Automatizados Obrigatórios (`core/tests/test_ops_security.py`)
- `test_login_rate_limit_retorna_429_apos_5_falhas_consecutivas`
- `test_protected_media_bloqueia_anonimo_sem_token_e_permite_token_assinado_ou_staff`
- `test_protected_media_bloqueia_path_traversal`
- `test_request_id_header_presente_e_logging_configurado`

#### 6. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py test core.tests.test_ops_security core.tests.test_security_audit core.tests.test_deploy_render --verbosity=2
```
Depois suíte completa: `.venv\Scripts\python.exe manage.py test`.  
**Commit sugerido:** `security(ops): configura LOGGING stdout, rate-limit no login e storage S3/R2`

---

### UPG-17 — Esteira CI/CD GitHub Actions (SQLite + PostgreSQL 16 + Docker) e Cron Jobs

- **Onda:** 4 | **Prioridade:** P2 | **Impacto:** Alto | **Esforço:** P | **Dependências:** `UPG-10A`, `UPG-16` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
`render.yaml:14` possui `autoDeploy: true` direto da branch no GitHub, **sem diretório `.github/workflows/`**. Um bug de migration, sintaxe incompatível com PostgreSQL ou falha de build Docker sobe direto para produção sem bloqueio prévio. Também não há agendamento automático de `processar_lotes_vencidos` e `consolidar_data_mart`.

#### 2. Mapa de Arquivos
- `[NEW] .github/workflows/ci.yml`
- `[NEW] .github/workflows/cron-rotinas.yml` (opcional/documentado caso o plano Free do Render não inclua Cron Jobs nativos sem cartão)
- `[MODIFY] render.yaml` (comentários instrutivos de ambiente)
- `[MODIFY] README.md` (badge + documentação do CI)

#### 3. Especificação Técnica Passo a Passo
1. **Criar `.github/workflows/ci.yml`** disparado em `push` e `pull_request` (`branches: [master, main]`):
   - **Job 1 (`test-sqlite`):** `ubuntu-latest`, `actions/setup-python@v5` (`3.12`), `sudo apt-get update && sudo apt-get install -y libgomp1 fonts-dejavu-core`, `pip install -r requirements.txt` (com cache pip), rodar:
     1. `python manage.py check`
     2. `DJANGO_DEBUG=False DJANGO_SECRET_KEY=ci-dummy-key-32-chars-minimum-000000 DJANGO_ALLOWED_HOSTS=example.com python manage.py check --deploy --fail-level ERROR`
     3. `python manage.py makemigrations --check --dry-run`
     4. `python manage.py test --verbosity=2`
   - **Job 2 (`test-postgres`):** mesmo setup com service container `postgres:16-alpine` (`POSTGRES_DB=bandex`, `POSTGRES_USER=bandex`, `POSTGRES_PASSWORD=bandex`, healthcheck `pg_isready`), rodando com `DATABASE_URL=postgres://bandex:bandex@localhost:5432/bandex` e `DJANGO_DEBUG=True` os comandos `migrate --noinput` e `test --verbosity=2` (pega divergências reais SQLite vs Postgres em constraints e `select_for_update`!).
   - **Job 3 (`docker-smoke`):** `docker build -t bandex:ci .` validando que `Dockerfile` + `collectstatic` compilam do zero.
2. **Documentar Rotinas Agendadas (`render.yaml` / `README.md`):**
   - `python manage.py processar_lotes_vencidos` (diário 00:30 BRT)
   - `python manage.py consolidar_data_mart` (diário 23:30 BRT)

#### 4. Armadilhas Conhecidas (Pitfalls)
- Em `Job 1`, ao rodar `check --deploy`, o Django avisa se `SESSION_COOKIE_SECURE`/`SECURE_SSL_REDIRECT` estiverem False; eles só ativam quando `DJANGO_DEBUG=False`, por isso passar `--fail-level ERROR` com `DJANGO_DEBUG=False` + key >= 32 chars + `DJANGO_ALLOWED_HOSTS=example.com`.
- No `Job 2` (PostgreSQL), garantir `DJANGO_DEBUG=True` (ou `ssl_require` desligado em localhost!) — **cuidado:** em `bandex/settings.py:130`, `dj_database_url.config(..., ssl_require=not DEBUG)` exige SSL quando `DEBUG=False`, e o container `postgres:16-alpine` padrão não tem SSL! Logo rodar testes Postgres no CI com `DJANGO_DEBUG=True` resolve perfeitamente.

#### 5. Verificação e Commit
Validar sintaxe YAML com Python (`pyyaml` se disponível ou script básico de indentação) e rodar localmente os mesmos comandos do Job 1:
```powershell
.venv\Scripts\python.exe manage.py check; if ($?) { .venv\Scripts\python.exe manage.py makemigrations --check --dry-run }; if ($?) { .venv\Scripts\python.exe manage.py test }
```
**Commit sugerido:** `ci(github): cria workflow CI com SQLite, Postgres 16 e build Docker`

---

### UPG-18 — Refatoração Estrutural: Pacote `core/views/admin/` e Templatetags `bandex_ui`

- **Onda:** 4 | **Prioridade:** P3 | **Impacto:** Médio (Manutenibilidade) | **Esforço:** M | **Dependências:** `UPG-09`, `UPG-12`, `UPG-13` | **Exige Migration?** Não

#### 1. Diagnóstico & Evidência no Código Atual
1. `core/views/admin_views.py` já possui **1.315 linhas (~58 KB)** misturando 7 domínios distintos (Dashboard Live, Cardápios, Otimizador IA, Instagram, Compras, Dossiê/Super-Log, Funcionários/Pontos) e ainda receberá views novas nos `UPG-09`, `UPG-12` e `UPG-13`.
2. Badges idênticos de Categoria (`BOLSISTA`/`ALOJADO`/`GERAL`), Elegibilidade e Status de Lote/Requisição repetem dezenas de linhas de CSS em 11+ templates (`central/index.html`, `analise_alunos.html`, `dossie_aluno.html`, `estoque/*`).

#### 2. Mapa de Arquivos
- `[NEW] core/views/admin/__init__.py`
- `[NEW] core/views/admin/dashboard.py`, `cardapios.py`, `otimizador.py`, `instagram.py`, `procurement.py`, `auditoria.py`, `governanca.py`
- `[MODIFY] core/views/__init__.py` (re-exportar de `.admin`)
- `[MODIFY] core/views/admin_views.py` (converter em shim fino de retrocompatibilidade re-exportando tudo de `.admin` OU remover após checar imports em testes)
- `[NEW] core/templatetags/__init__.py`, `core/templatetags/bandex_ui.py`
- `[NEW] templates/partials/badges/_badge.html`
- `[MODIFY]` templates que duplicam badges

#### 3. Especificação Técnica Passo a Passo
1. Dividir `admin_views.py` por responsabilidade em `core/views/admin/`, garantindo 100% de compatibilidade com `core/views/__init__.py` e qualquer `import core.views.admin_views`.
2. Criar `core/templatetags/bandex_ui.py` com `@register.inclusion_tag("partials/badges/_badge.html")` para `badge_categoria(estudante)`, `badge_elegibilidade(estudante)`, `badge_status_lote(lote)`, `badge_status_requisicao(requisicao)`, substituindo os `{% if %}` repetidos nos templates.

#### 4. Armadilhas Conhecidas (Pitfalls)
- Se algum teste usar `patch("core.views.admin_views.X")`, verifique antes com `Select-String -Path core\**\*.py -Pattern "admin_views"` e preserve o módulo shim se necessário.

#### 5. Verificação e Commit
```powershell
.venv\Scripts\python.exe manage.py check; if ($?) { .venv\Scripts\python.exe manage.py test --verbosity=2 }
```
**Commit sugerido:** `refactor(views): modulariza admin_views em pacote e cria templatetags bandex_ui`

---

## Seção 3 — Referência Cruzada com `docs/PLANO_REESTRUTURACAO_MODULO_ESTOQUE.md` (Delta pós-`3e1c71f`)

A tabela abaixo concilia o documento anterior de estoque (escrito antes da auditoria de segurança `3e1c71f`) com o estado real atual do código:

| Item Anterior | Descrição Resumida | Status no Código Atual (`f45d711`) | Onde Tratar Neste Plano |
| :--- | :--- | :--- | :--- |
| **BUG-01** | Lotes vencidos ocultos + capital vencido somado no KPI | **Pendente** (`stock_engine_service.py:579` não filtra `data_validade__gte=hoje`) | `UPG-10A` |
| **BUG-02** | `registrar_perda_avaria` ignora `SAIDA_VALIDADE` e `SAIDA_DESCARTE_CONTAMINACAO` | **Pendente** (`stock_engine_service.py:487` fixa `PERDA_AVARIA`) | `UPG-10A` |
| **BUG-03** | Bloqueio transacional em local com inventário `ABERTO` (`InventarioBloqueadoError`) | **Parcialmente Resolvido** (`_verificar_local_em_inventario` ativo em `L92-99`); falta fluxo 2 etapas e lock em `CONCILIADO` | `UPG-10D` |
| **BUG-04** | `<select>` estático + perda de estado + sem `data_fabricacao` em `entrada_nf.html` | **Pendente** (`estoque_views.py:152` lê `item_fabricacao[]` ausente no HTML) | `UPG-10D` |
| **BUG-05** | Sinais/cores de `AJUSTE_INVENTARIO_*` e `TRANSFERENCIA` no ledger | **Pendente** | `UPG-10A` |
| **BUG-06** | N+1 `{{ req.itens.count }}`, `[:30]`, `[:5]`, falta de paginação | **Pendente** (`estoque_views.py:296-322, 421`) | `UPG-10A` / `UPG-10B` |
| **BUG-07** | Dropdown único de lotes sem filtro/max em `avaria_form.html` | **Pendente** (`estoque_views.py:222-235`) | `UPG-10D` |
| **BUG-08** | Vazamento de exceção bruta `f"... {e}"` em `estoque_views.py` | **Resolvido em `3e1c71f`** (`logger.exception` + mensagem genérica em `L208-211, 281-284`) | — (Já resolvido!) |
| **BUG-09** | Falta de `[x-cloak]`, `role="dialog"`/`Escape` no modal de inventário e `dark:` | **`[x-cloak]` e `dark:` -> `UPG-02`; ARIA modal -> `UPG-15`** | `UPG-02` / `UPG-15` |
| **BUG-10** | `status_choices` morto em `inventario_list.html` | **Pendente** (`estoque_views.py:451`) | `UPG-10D` |
| **GAP-01..09** | Transferência, Lotes global, Quarentena/Vencidos, Ledger CSV, Histórico NF/Avarias, Cadastros, Compras órfão, Inventário cego | **Pendentes** (`transferir_lote_local` pronto em `L508-567`, sem UI) | `UPG-10B` / `UPG-10C` / `UPG-10D` |
| **Novo Bug A** | Crash HTTP 500 ao abrir 2º inventário `ABERTO` no mesmo local (`estoque_views.py:476-483`) | **Ativo no código atual!** | `UPG-10A` |
| **Novo Bug B** | Impossível cancelar `InventarioEstoque` (trava o almoxarifado) + template testa `!= 'APROVADO'` | **Ativo no código atual!** | `UPG-10A` |
| **Novo Bug C** | Impossível cancelar `RequisicaoProducao` + `cardapios_sem_req` usa `isnull=True` | **Ativo no código atual!** | `UPG-10A` |

---

## Seção 4 — Checklist Global de Regressão & Roteiro de Validação Final

Após concluir qualquer onda (ou ao finalizar todos os 18 upgrades), execute esta bateria completa no PowerShell 5.1:

```powershell
# 1. Integridade Django e Migrations Pendentes
.venv\Scripts\python.exe manage.py check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 2. Auditoria Estática de Segurança (Zero |safe, x-html, joblib, senhas hardcoded, alert/confirm)
Select-String -Path templates\**\*.html -Pattern "\|safe|\{% autoescape off|x-html="
Select-String -Path core\**\*.py -Pattern "joblib\.load|pickle\.loads"
Select-String -Path templates\**\*.html, static\js\*.js -Pattern "\balert\(|\bprompt\("

# 3. Suíte Completa de Testes Automatizados
.venv\Scripts\python.exe manage.py test --verbosity=2
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 4. Verificação de Produção (Simulate Render Build)
$env:DJANGO_DEBUG="False"
$env:DJANGO_SECRET_KEY="ci-validation-key-with-more-than-32-chars-0000"
$env:DJANGO_ALLOWED_HOSTS="example.com"
.venv\Scripts\python.exe manage.py check --deploy --fail-level ERROR
Remove-Item Env:\DJANGO_DEBUG, Env:\DJANGO_SECRET_KEY, Env:\DJANGO_ALLOWED_HOSTS
```

### Critérios Finais de Aprovação do Projeto Pós-Upgrades
- [ ] **Segurança:** todos os testes de `core/tests/test_security_audit.py` + `test_ops_security.py` verdes; CSP ativo sem `'unsafe-inline'`/`'unsafe-eval'` após `UPG-14`; rate-limit 429 em `/login/`; `/media/` protegido.
- [ ] **Integridade Financeira e Estoque:** `LogAcessoBandejao`, `TransacaoFinanceira`, `MovimentacaoEstoque`, `EstornoAcesso` e `AuditEvent` 100% append-only (`ImmutableLedgerModel`); nenhum estoque útil contaminado por lotes vencidos; cancelamentos de requisição e inventário funcionando sem erro 500.
- [ ] **UX & Acessibilidade:** 0 diálogos `alert()`/`confirm()`/`prompt()` nativos; modo escuro universal via navbar global; todas as listagens paginadas via `_pagination.html` sem duplicar `?page=`; zero `<label>` órfãos ou `<img>` sem `alt`; página pública `/cardapio/` operando sem login.
- [ ] **Performance & CI:** N+1 eliminados com `assertNumQueries`; batch forecasting ativo; 9 blocos de índices migrados; workflow `.github/workflows/ci.yml` validando SQLite, PostgreSQL 16 e Docker.
