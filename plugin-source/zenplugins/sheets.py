"""Sheets exports use a separately consented Drive connection of the same user."""
import re
from flask import abort
from .context import current
from .business import business_principal, positive, label
from .google import Google
from .http import external, ProviderFailure


def run(grant_id,operation,params):
    business_principal(grant_id,'sheets')
    ctx=current(); drive=Google(ctx.sibling('zencrm-google-drive'))
    if operation=='test':
        if params: abort(400)
        drive.access_token()
        return {'ok':True,'message':'Osobiste połączenie Google jest gotowe do eksportu.'}
    if operation!='export' or set(params)-{'source','title','client_ids','report'}: abort(400)
    source=params.get('source'); title=params.get('title','Raport ZenCRM')
    if not isinstance(title,str) or not 1<=len(title.strip())<=120 or any(ord(c)<32 for c in title): abort(400)
    identifiers=[]
    if source=='clients':
        ctx.require('clients.read'); identifiers=params.get('client_ids')
        if not isinstance(identifiers,list) or not 1<=len(identifiers)<=100 or len(set(positive(i) for i in identifiers))!=len(identifiers): abort(400)
        clients=[ctx.client(identifier) for identifier in identifiers]
        table=[['ID','Nazwa','Firma','E-mail','Telefon','Status']]+[[str(c.id),c.name,c.company or '',c.email or '',c.phone or '',c.status or ''] for c in clients]
    elif source=='report':
        report=ctx.call('reports.aggregate',params.get('report',{}))
        table=[['Raport',report['entity']],['Utworzono',report['generated_at']],['Łącznie',str(report['total'])],[],['Grupa','Liczba','Udział (%)','Kwota nominalna']]
        table += [[row.get('label') or ('Pozostałe' if row.get('other') else 'Brak'),str(row['count']),str(row['percent']),str(row.get('amount',''))] for row in report['rows']]
    else: abort(400)
    def check():
        ctx.check(); drive.check()
        for identifier in identifiers: ctx.client(identifier)
    body={'properties':{'title':title.strip()},'sheets':[{'properties':{'title':'ZenCRM'},'data':[{
        'startRow':0,'startColumn':0,'rowData':[{'values':[{'userEnteredValue':{'stringValue':label(cell,2000)}} for cell in row]} for row in table]}]}]}
    check(); token=drive.access_token()
    try: result=external('POST','https://sheets.googleapis.com/v4/spreadsheets',headers={'Authorization':'Bearer '+token},payload=body)
    except ProviderFailure: check(); abort(502,description='Nie udało się utworzyć arkusza. Włącz Sheets API w projekcie Google.')
    check(); identifier=result.get('spreadsheetId') if isinstance(result,dict) else None
    if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}',identifier): abort(502)
    indexed=True
    try:
        check(); external('PATCH','https://www.googleapis.com/drive/v3/files/'+identifier,
            headers={'Authorization':'Bearer '+token},payload={'appProperties':{'zencrm_scope':drive.tag()}})
    except ProviderFailure: indexed=False
    check(); ctx.audit('sheets.export')
    return {'ok':True,'id':identifier,'url':'https://docs.google.com/spreadsheets/d/'+identifier+'/edit',
        'rows':len(table),'indexed_in_drive':indexed,'message':'Arkusz został utworzony.'}
