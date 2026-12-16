"""Data-only definitions shared by the CRM host and the manifest catalog."""
BUSINESS = {
    'slack': {'name':'Slack','icon':'message','scope':'integrations.slack','description':'Powiadomienia o klientach na kanale Slack. Własny webhook i wybór automatycznych zdarzeń.',
        'extra':['clients.read','events.clients'],'fields':{'webhook':'secret'},'category':'Integracje'},
    'n8n': {'name':'n8n','icon':'workflow','scope':'integrations.n8n','description':'Uruchamiaj automatyzacje n8n po zmianach klientów lub ręcznie dla wybranego klienta.',
        'extra':['clients.read','events.clients'],'fields':{'webhook':'secret','header_token':'secret'},'category':'Integracje'},
    'fakturownia': {'name':'Fakturownia','icon':'receipt','scope':'integrations.fakturownia','description':'Faktury przypisanych klientów, statusy płatności i pobieranie PDF. Dopasowanie klienta przez NIP lub e-mail.',
        'extra':['clients.read'],'fields':{'origin':'text','api_token':'secret'},'category':'Sprzedaż'},
    'brevo': {'name':'Brevo','icon':'mail','scope':'integrations.brevo','description':'Dodawaj wybranych klientów CRM do wskazanej listy kontaktów Brevo.',
        'extra':['clients.read'],'fields':{'api_token':'secret'},'category':'Integracje'},
    'woocommerce': {'name':'WooCommerce','icon':'cart','scope':'integrations.woocommerce','description':'Przeglądaj zamówienia i historię zakupów wybranego klienta ze sklepu WooCommerce.',
        'extra':['clients.read'],'fields':{'origin':'text','consumer_key':'secret','consumer_secret':'secret'},'category':'Sprzedaż'},
    'baselinker': {'name':'Base / BaseLinker','icon':'warehouse','scope':'integrations.baselinker','description':'Zamówienia klientów, katalogi produktów i podgląd stanów magazynowych konta Base.',
        'extra':['clients.read'],'fields':{'api_token':'secret'},'category':'Sprzedaż'},
    'sheets': {'name':'Google Sheets','icon':'spreadsheet','scope':'integrations.sheets','description':'Zapisuj raporty i wybranych klientów w nowych arkuszach Google. Wykorzystuje osobiste połączenie Google Drive.',
        'extra':['clients.read','reports.read'],'fields':{},'category':'Raporty'},
}
ICONS = {'apps','chart','users','checklist','drive','message','workflow','receipt','mail','cart','warehouse','spreadsheet','folder','document','calendar','settings'}


def app_id(provider):
    return 'zencrm-'+provider


def provider_for(app):
    return next((name for name in BUSINESS if app.id == app_id(name)), None)
