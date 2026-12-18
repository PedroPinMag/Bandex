from django.contrib.auth import views as auth_views
from django.urls import path
from core import views

app_name = "core"

from core.views.auth_views import BandexLoginView

urlpatterns = [
    # Autenticação
    path("login/", BandexLoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(next_page="core:login"), name="logout"),

    # Geral / Portal Inicial & Cardápio Público
    path("", views.HomePortalView.as_view(), name="portal"),
    path("cardapio/", views.CardapioPublicoSemanaView.as_view(), name="cardapio_publico"),
    path("api/v1/publico/cardapio-semana/", views.CardapioPublicoAPIView.as_view(), name="api_cardapio_publico"),

    # Módulo 1 - Ponto de Entrada (Catraca Dual-Screen)
    path("portaria/", views.SelecionarPontoEntradaView.as_view(), name="portaria_seletor"),
    path("portaria/operador/<slug:codigo_ponto>/", views.OperadorCatracaView.as_view(), name="portaria_operador"),
    path("portaria/visor/<slug:codigo_ponto>/", views.MonitorEstudanteView.as_view(), name="portaria_visor"),
    path("api/v1/portaria/validar/", views.ValidarEntradaAPIView.as_view(), name="api_validar_entrada"),
    path("api/v1/portaria/estado/<slug:codigo_ponto>/", views.EstadoPontoAPIView.as_view(), name="api_estado_ponto"),
    path("api/v1/portaria/historico/<slug:codigo_ponto>/", views.HistoricoPontoAPIView.as_view(), name="api_historico_ponto"),
    path("api/v1/portaria/estornar/<int:log_id>/", views.EstornarAcessoAPIView.as_view(), name="api_estornar_acesso"),

    # Módulo 2 - Central de Créditos e Manutenção do Perfil
    path("central/", views.CentralCreditosHubView.as_view(), name="central_hub"),
    path("central/estudante/novo/", views.EstudanteCreateView.as_view(), name="estudante_create"),
    path("central/estudante/<int:pk>/editar/", views.EstudanteUpdateView.as_view(), name="estudante_update"),
    path("central/estudante/<int:pk>/cartao-qr/", views.CartaoQRCodeView.as_view(), name="cartao_qr"),
    path("api/v1/central/recarga/", views.AdicionarSaldoAPIView.as_view(), name="api_recarga_saldo"),
    path("api/v1/central/busca/", views.BuscarEstudantesAPIView.as_view(), name="api_buscar_estudantes"),
    path("api/v1/central/consulta/<str:matricula>/", views.ConsultarEstudanteAPIView.as_view(), name="api_consultar_estudante"),
    path("api/v1/central/estudante/<int:pk>/extrato/", views.ExtratoEstudanteAPIView.as_view(), name="api_extrato_estudante"),
    path("api/v1/central/estorno/", views.EstornarTransacaoAPIView.as_view(), name="api_estornar_transacao"),
    path("central/fechamento/", views.FechamentoCaixaView.as_view(), name="central_fechamento"),
    path("central/fechamento/exportar-csv/", views.FechamentoCaixaCSVView.as_view(), name="central_fechamento_csv"),
    path("central/estudantes/importar/", views.EstudanteImportarView.as_view(), name="central_estudantes_importar"),
    path("central/estudantes/modelo-csv/", views.EstudanteModeloCSVView.as_view(), name="central_estudantes_modelo_csv"),
    path("central/estudantes/exportar-csv/", views.EstudanteExportarCSVView.as_view(), name="central_estudantes_exportar_csv"),

    # Módulo de Cardápios & Nutrição (Hub Dedicado - Fase 2)
    path("cardapios/", views.CardapioListCreateView.as_view(), name="cardapios_hub"),
    path("cardapios/novo/", views.CardapioCadastrarView.as_view(), name="cardapio_novo"),
    path("cardapios/<int:pk>/editar/", views.CardapioCadastrarView.as_view(), name="cardapio_editar"),
    path("cardapios/<int:pk>/excluir/", views.CardapioDeleteView.as_view(), name="cardapio_excluir"),
    path("cardapios/duplicar-semana/", views.CardapioDuplicarSemanaView.as_view(), name="cardapio_duplicar_semana"),
    path("cardapios/otimizador-ia/", views.MenuOptimizationView.as_view(), name="cardapios_ia"),
    path("cardapios/instagram/", views.InstagramCardapioGeneratorView.as_view(), name="instagram_generator"),
    path("cardapios/instagram/imagem/", views.InstagramCardapioImagemStreamView.as_view(), name="instagram_imagem"),
    path("cardapios/instagram/zip/", views.InstagramCardapioZipStreamView.as_view(), name="instagram_zip"),
    path("cardapios/componentes/", views.ComponenteListView.as_view(), name="componentes_list"),
    path("cardapios/componentes/novo/", views.ComponenteCreateView.as_view(), name="componente_create"),
    path("cardapios/componentes/<int:pk>/editar/", views.ComponenteUpdateView.as_view(), name="componente_update"),
    path("cardapios/componentes/<int:pk>/toggle/", views.ComponenteToggleAtivoView.as_view(), name="componente_toggle"),

    # Módulo de Estoque & Almoxarifado (Hub Dedicado - Fase 4)
    path("estoque/", views.EstoqueHubDashboardView.as_view(), name="estoque_hub"),
    path("estoque/entradas/nova/", views.EntradaNotaFiscalView.as_view(), name="estoque_entrada_nf"),
    path("estoque/avarias/nova/", views.RegistroAvariaView.as_view(), name="estoque_avaria_nova"),
    path("estoque/requisicoes/", views.RequisicoesProducaoListView.as_view(), name="estoque_requisicoes"),
    path("estoque/requisicoes/<int:pk>/", views.RequisicaoProducaoDetailView.as_view(), name="estoque_requisicao_detail"),
    path("estoque/insumos/", views.InsumoCatalogoListView.as_view(), name="estoque_insumos_list"),
    path("estoque/lotes/", views.LoteGlobalListView.as_view(), name="estoque_lotes_list"),
    path("estoque/lotes/<int:pk>/transferir/", views.LoteTransferirView.as_view(), name="estoque_lote_transferir"),
    path("estoque/lotes/<int:pk>/quarentena/", views.LoteQuarentenaView.as_view(), name="estoque_lote_quarentena"),
    path("estoque/movimentacoes/", views.MovimentacoesGlobalListView.as_view(), name="estoque_movimentacoes"),
    path("estoque/requisicoes/<int:pk>/romaneio/", views.RequisicaoRomaneioPrintView.as_view(), name="estoque_requisicao_romaneio"),
    path("api/v1/estoque/insumos/busca/", views.EstoqueInsumosBuscaAPIView.as_view(), name="api_estoque_insumos_busca"),
    path("api/v1/estoque/lotes/busca/", views.EstoqueLotesBuscaAPIView.as_view(), name="api_estoque_lotes_busca"),
    path("estoque/insumos/<int:pk>/lotes/", views.InsumoLotesDetailView.as_view(), name="estoque_insumo_lotes"),
    path("estoque/inventario/", views.InventarioEstoqueListView.as_view(), name="estoque_inventario"),
    path("estoque/inventario/<int:pk>/", views.InventarioContagemView.as_view(), name="estoque_inventario_contagem"),

    # Módulo 3 - Administração e Governança Operacional
    path("administracao/", views.AdminDashboardLiveView.as_view(), name="admin_dashboard"),
    path("administracao/alunos/", views.AnaliseAlunosListView.as_view(), name="admin_alunos"),
    path("administracao/alunos/acao-lote/", views.EstudanteAcaoLoteView.as_view(), name="admin_alunos_acao_lote"),
    path("administracao/alunos/<int:pk>/", views.DossieAlunoDetailView.as_view(), name="dossie_aluno"),
    path("administracao/super-log/", views.SuperLogAuditoriaView.as_view(), name="admin_super_log"),
    path("administracao/super-log/exportar-csv/", views.ExportarSuperLogCSVView.as_view(), name="exportar_super_log_csv"),
    path("administracao/compras/", views.ProcurementDashboardView.as_view(), name="admin_compras"),
    path("administracao/compras/exportar-excel/", views.ProcurementExportExcelView.as_view(), name="admin_compras_exportar_excel"),
    path("administracao/compras/exportar-pdf/", views.ProcurementExportPDFView.as_view(), name="admin_compras_exportar_pdf"),

    # Aliases de compatibilidade para Cardápios na Administração
    path("administracao/cardapios/", views.CardapioListCreateView.as_view(), name="admin_cardapios"),
    path("administracao/cardapios/novo/", views.CardapioCadastrarView.as_view(), name="admin_cardapio_novo"),
    path("administracao/cardapios/<int:pk>/editar/", views.CardapioCadastrarView.as_view(), name="admin_cardapio_editar"),
    path("administracao/cardapios/otimizador-ia/", views.MenuOptimizationView.as_view(), name="admin_cardapios_ia"),
    path("administracao/cardapios/instagram/", views.InstagramCardapioGeneratorView.as_view(), name="admin_instagram_generator"),
    path("administracao/cardapios/instagram/imagem/", views.InstagramCardapioImagemStreamView.as_view(), name="admin_instagram_imagem"),
    path("administracao/cardapios/instagram/zip/", views.InstagramCardapioZipStreamView.as_view(), name="admin_instagram_zip"),
    path("administracao/componentes/novo/", views.ComponenteCreateView.as_view(), name="admin_componente_create"),

    # APIs Operacionais e de Governança
    path("api/v1/administracao/turno/", views.AlterarStatusTurnoAPIView.as_view(), name="api_alterar_turno"),
    path("api/v1/administracao/live-metrics/", views.LiveMetricsAPIView.as_view(), name="api_live_metrics"),

    # APIs de Cardápios & Planejamento Nutricional
    path("api/v1/administracao/componentes/busca/", views.ComponenteBuscaAPIView.as_view(), name="api_componentes_busca"),
    path("api/v1/administracao/componentes/rapido/", views.ComponenteRapidoAPIView.as_view(), name="api_componentes_rapido"),
    path("api/v1/administracao/modelos-cardapio/", views.RefeicaoPreProgramadaListAPIView.as_view(), name="api_modelos_list"),
    path("api/v1/administracao/modelos-cardapio/novo/", views.RefeicaoPreProgramadaSalvarAPIView.as_view(), name="api_modelo_salvar"),
    path("api/v1/administracao/modelos-cardapio/<int:pk>/excluir/", views.RefeicaoPreProgramadaExcluirAPIView.as_view(), name="api_modelo_excluir"),
    path("api/v1/administracao/cardapios/instagram/seed-semana/", views.InstagramCardapioSeedSemanaAPIView.as_view(), name="api_instagram_seed_semana"),
    path("api/v1/administracao/cardapios/otimizar-ia/", views.MenuOptimizationGenerateAPIView.as_view(), name="api_cardapios_otimizar_ia"),
    path("api/v1/administracao/cardapios/aprovar-ia/", views.MenuOptimizationApproveAPIView.as_view(), name="api_cardapios_aprovar_ia"),
    path("api/v1/administracao/compras/calcular/", views.ProcurementCalculateAPIView.as_view(), name="api_compras_calcular"),
    path("api/v1/administracao/compras/atualizar-estoque/", views.ProcurementUpdateStockAPIView.as_view(), name="api_compras_atualizar_estoque"),

    # Gestão de Funcionários & Pontos (Admin)
    path("administracao/funcionarios/", views.FuncionarioListView.as_view(), name="admin_funcionarios"),
    path("administracao/funcionarios/novo/", views.FuncionarioCreateView.as_view(), name="admin_funcionario_create"),
    path("administracao/funcionarios/<int:pk>/editar/", views.FuncionarioUpdateView.as_view(), name="admin_funcionario_update"),
    path("administracao/pontos/", views.PontoDeEntradaAdminListView.as_view(), name="admin_pontos"),
    path("administracao/pontos/novo/", views.PontoDeEntradaCreateView.as_view(), name="admin_ponto_create"),
    path("administracao/pontos/<int:pk>/editar/", views.PontoDeEntradaUpdateView.as_view(), name="admin_ponto_update"),
    path("administracao/pontos/<int:pk>/toggle/", views.PontoDeEntradaToggleStatusView.as_view(), name="admin_ponto_toggle"),
    path("administracao/calendario/", views.CalendarioAcademicoView.as_view(), name="admin_calendario"),
    path("administracao/calendario/aplicar-periodo/", views.CalendarioAplicarPeriodoView.as_view(), name="admin_calendario_aplicar"),
    path("administracao/ia-saude/", views.IASaudeDashboardView.as_view(), name="admin_ia_saude"),
    path("administracao/alunos/<int:pk>/pdf/", views.DossieAlunoPDFView.as_view(), name="admin_aluno_pdf"),
]
