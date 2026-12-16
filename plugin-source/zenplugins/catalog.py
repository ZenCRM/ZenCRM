"""Installable remote manifests; there are no CRM-owned provider operations."""
from .registry import BUSINESS, app_id


def definitions(base):
    specs=[('zencrm-google-drive','Google Drive','drive',['drive.files'], 'Integracje'),
           ('zencrm-report-studio','Studio raportów','chart',['reports.read'], 'Raporty'),
           ('zencrm-work-summary','Podsumowanie pracy','chart',['reports.read'], 'Raporty'),
           ('zencrm-client-directory','Katalog klientów','users',['clients.read'], 'Sprzedaż'),
           ('zencrm-task-list','Lista zadań','checklist',['tasks.read'], 'Organizacja pracy')]
    specs += [(app_id(provider),item['name'],item['icon'],[item['scope'],*item['extra']],item['category']) for provider,item in BUSINESS.items()]
    result=[]
    for identifier,name,icon,scopes,category in specs:
        placements=[{'id':'main','slot':'app.page','label':name,'url':base+'/apps/'+identifier}]
        if identifier in ('zencrm-fakturownia','zencrm-woocommerce','zencrm-baselinker'):
            placements.append({'id':'client','slot':'client.detail.tab','label':name,'url':base+'/apps/'+identifier})
        if identifier=='zencrm-work-summary':
            placements.append({'id':'dashboard','slot':'dashboard.widget','label':name,'url':base+'/apps/'+identifier})
        manifest={'manifest_version':1,'api_version':1,'id':identifier,'name':name,'version':'2.0.0',
            'description':'Niezależna aplikacja ZenPLUGINS: '+name+'. Własny backend i widok.',
            'type':'remote','authentication':'pkce','icon':icon,'scopes':sorted(set(['app.identity',*scopes])),
            'placements':placements,'views':[{'id':'main','label':name,'placement':'main','icon':icon,'menu':'main'}],
            'redirect_uris':[base+'/oauth/callback']}
        if identifier in ('zencrm-slack','zencrm-n8n'): manifest['event_url']=base+'/events/'+identifier
        result.append({'manifest':manifest,'category':category,'badge':name[:2].upper()})
    return result


def local_definitions():
    """Downloadable package releases; no public backend domain is required."""
    result = definitions('https://unused.example.com')
    for item in result:
        manifest = item['manifest']
        manifest.update(type='local', version='2.1.4', package_api=1, entrypoint='plugin:create_plugin',
            description='Plugin uruchamiany lokalnie w Twoim CRM: ' + manifest['name'] + '.')
        for key in ('authentication', 'redirect_uris', 'event_url'): manifest.pop(key, None)
        for placement in manifest['placements']:
            placement['path'] = '/apps/' + manifest['id']; placement.pop('url')
        if manifest['id'] == 'zencrm-google-drive': manifest['public_routes'] = ['/google/start', '/google/callback']
        if manifest['id'] in ('zencrm-slack', 'zencrm-n8n'):
            manifest['events'] = ['client.created.v1', 'client.updated.v1', 'client.archived.v1']
    return result
