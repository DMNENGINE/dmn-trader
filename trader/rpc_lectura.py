"""Consultas Solana limitadas a lectura; nunca firma ni transmite transacciones."""
import json,os,urllib.request
from .contabilidad_gmgn import natural,cantidad

METODOS=frozenset(('getBalance','getTokenAccountsByOwner','getSignatureStatuses','getSignaturesForAddress'))

def consultar(metodo,parametros):
    if metodo not in METODOS:raise ValueError('RPC de escritura no permitido')
    url=os.environ.get('DMN_SOLANA_RPC_URL','https://api.mainnet-beta.solana.com')
    request=urllib.request.Request(url,data=json.dumps({'jsonrpc':'2.0','id':1,'method':metodo,'params':parametros},allow_nan=False).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=10) as response:
        raw=response.read(2000001)
    if len(raw)>2000000:raise ValueError('respuesta RPC excesiva')
    data=json.loads(raw)
    if data.get('error') or 'result' not in data:raise ValueError('consulta RPC no disponible')
    return data['result']

def tokens(wallet,token):
    r=consultar('getTokenAccountsByOwner',[wallet,{'mint':token},{'encoding':'jsonParsed','commitment':'finalized'}])
    slot=natural(r['context']['slot']);seen=set();total=0;decimals=None
    if not isinstance(r.get('value'),list):raise ValueError('cuentas ausentes')
    for row in r['value']:
        key=row.get('pubkey');info=row['account']['data']['parsed']['info'];n=info['tokenAmount']
        d=natural(n['decimals'])
        if not isinstance(key,str) or not key or key in seen or info.get('owner')!=wallet or info.get('mint')!=token or d>18 or (decimals is not None and d!=decimals):raise ValueError('cuenta token fuera de ambito')
        seen.add(key);decimals=d;total+=cantidad(n['amount'])
    return {'atomico':str(total),'decimales':decimals,'slot':slot}

TOKEN_PROGRAM='TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'

def cuentas_token(wallet):
    """Cuentas de token de la wallet y renta que siguen reteniendo. Solo lectura: cerrar una cuenta exige firmar."""
    if not isinstance(wallet,str) or not wallet:raise ValueError('wallet ausente')
    r=consultar('getTokenAccountsByOwner',[wallet,{'programId':TOKEN_PROGRAM},{'encoding':'jsonParsed','commitment':'finalized'}])
    if not isinstance(r,dict) or not isinstance(r.get('value'),list) or len(r['value'])>500:raise ValueError('cuentas token ausentes o excesivas')
    slot=natural((r.get('context') or {}).get('slot'));n=vacias=lamports=0;mints=[]
    for row in r['value']:
        try:
            info=row['account']['data']['parsed']['info'];cantidad_texto=info['tokenAmount']['amount']
            dueno=info.get('owner');mint=info.get('mint');lam=natural(row['account'].get('lamports'))
        except (KeyError,TypeError,ValueError):raise ValueError('cuenta token fuera de ambito') from None
        if dueno!=wallet or not isinstance(mint,str) or not mint or not isinstance(cantidad_texto,str) or not cantidad_texto.isdigit():raise ValueError('cuenta token fuera de ambito')
        n+=1
        if int(cantidad_texto)==0:
            vacias+=1;lamports+=lam;mints.append(mint)
    return {'slot':slot,'cuentas':n,'vacias':vacias,'recuperable_sol':lamports/1e9,'mints_vacios':mints[:20]}

def firmas(signatures):
    if not signatures:return []
    result=consultar('getSignatureStatuses',[signatures,{'searchTransactionHistory':True}])
    values=result.get('value')
    if not isinstance(values,list) or len(values)!=len(signatures):raise ValueError('estados incompletos')
    for v in values:
        if v is not None and (not isinstance(v,dict) or 'err' not in v or v.get('confirmationStatus') not in ('processed','confirmed','finalized')):raise ValueError('estado invalido')
    return values
