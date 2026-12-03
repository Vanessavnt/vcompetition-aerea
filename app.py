import os, json, secrets, urllib.request, urllib.error
from datetime import datetime, date
from pathlib import Path
from fastapi import FastAPI, Request, Form, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from mutagen.mp3 import MP3

BASE=Path(__file__).parent
MAX_UPLOAD=8*1024*1024; MAX_MUSIC=20*1024*1024; MAX_MUSIC_SECONDS=160
ALLOWED={'.pdf','.jpg','.jpeg','.png'}; BUCKET='registration-files'
SUPABASE_URL=os.getenv('SUPABASE_URL','').rstrip('/'); SUPABASE_KEY=os.getenv('SUPABASE_KEY','')
app=FastAPI(title='VCOMPETITION 2027 - Aerea e Danze Accademiche')
templates=Jinja2Templates(directory=str(BASE/'templates'))
app.mount('/static',StaticFiles(directory=str(BASE/'static')),name='static')
SPECIALTIES=['Tessuto Aereo','Cerchio Aereo','Amaca','Palo Aereo','Bungee Dance','Pole Dance','Arti Varie']
AGES=['Baby (4–7)','Kids (8–10)','Teen (11–13)','Juniores (14–16)','Seniores (17–25)','Over 26']
LEVELS=['Principiante','Intermedio','Avanzato','Istruttore']
AGE_RANGES={'Baby (4–7)':(4,7),'Kids (8–10)':(8,10),'Teen (11–13)':(11,13),'Juniores (14–16)':(14,16),'Seniores (17–25)':(17,25),'Over 26':(27,150)}
EVENT_DATE=date(2027,1,30)
ACADEMIC_DISCIPLINES=[
    'Classico','Contemporaneo','Moderno','Heels','Danze tradizionali',
    'Hip Hop','Reggaeton','Danze caraibiche e SHINE','Latino americano',
    'Danze coreografiche','Fitness Dance','Arti varie'
]
ACADEMIC_SECTIONS=['Assolo','Duo','Piccolo gruppo','Medio gruppo','Grande gruppo']
ACADEMIC_MAX_SECONDS={'Assolo':120,'Duo':150,'Piccolo gruppo':180,'Medio gruppo':180,'Grande gruppo':180}

def sb(path,method='GET',payload=None,raw=None,ctype='application/json',headers_extra=None):
    if not SUPABASE_URL or not SUPABASE_KEY: raise HTTPException(500,'Configurazione Supabase mancante')
    h={'apikey':SUPABASE_KEY,'Authorization':'Bearer '+SUPABASE_KEY}
    if ctype:h['Content-Type']=ctype
    if headers_extra:h.update(headers_extra)
    data=raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
    req=urllib.request.Request(SUPABASE_URL+path,data=data,headers=h,method=method)
    try:
        with urllib.request.urlopen(req,timeout=60) as res:return res.read()
    except urllib.error.HTTPError as e:raise HTTPException(500,'Errore Supabase: '+e.read().decode('utf-8','replace')[:500])
def upload(path,data,mime): sb('/storage/v1/object/'+BUCKET+'/'+path,'POST',raw=data,ctype=mime,headers_extra={'x-upsert':'true'})
def download(path):return sb('/storage/v1/object/'+BUCKET+'/'+path,ctype=None)
def delete_storage(path):
    try:sb('/storage/v1/object/'+BUCKET,'DELETE',payload={'prefixes':[path]})
    except:pass
def insert(item):
    result=json.loads(sb('/rest/v1/registrations','POST',payload={'data':item},headers_extra={'Prefer':'return=representation'}))
    return result[0]['id']
def rows_from_db():
    result=json.loads(sb('/rest/v1/registrations?select=id,data&order=id.desc',ctype=None))
    rows=[]
    for r in result:
        item=dict(r.get('data') or {});item['id']=r['id'];item['performances_obj']=item.get('performances',[])
        rows.append(item)
    return rows

@app.get('/',response_class=HTMLResponse)
def home(request:Request):return templates.TemplateResponse('index.html',{'request':request,'specialties':SPECIALTIES,'ages':AGES,'levels':LEVELS})

@app.get('/iscrizione-aerea',response_class=HTMLResponse)
def aerial_page(request:Request):
    return templates.TemplateResponse('aerea.html',{'request':request,'specialties':SPECIALTIES,'ages':AGES,'levels':LEVELS})

@app.post('/iscrizione')
async def register(request:Request,kind:str=Form(...),school:str=Form(''),contact:str=Form(...),email:str=Form(...),phone:str=Form(...),athlete_names:str=Form(''),performance_data:str=Form(...),payment_method:str=Form(...),notes:str=Form(''),receipt:UploadFile|None=File(None),music_files:list[UploadFile]=File(...),privacy:str=Form(...),rules:str=Form(...)):
    if privacy!='yes' or rules!='yes':raise HTTPException(400,'Consensi obbligatori mancanti')
    if kind not in ('Scuola','Singolo atleta'):raise HTTPException(400,'Tipologia non valida')
    if payment_method not in ('successivo','bonifico'):raise HTTPException(400,'Metodo di pagamento non valido')
    try:performances=json.loads(performance_data)
    except:raise HTTPException(400,'Dati esibizioni non validi')
    if not isinstance(performances,list) or not performances:raise HTTPException(400,'Inserisci almeno una esibizione')
    if len(music_files)!=len(performances):raise HTTPException(400,'Carica un file MP3 per ogni esibizione')
    total=0
    for p in performances:
        if not isinstance(p,dict):raise HTTPException(400,'Dati esibizione non validi')
        section=p.get('section');specialty=p.get('specialty')
        if section not in ('Assolo','Duo') or specialty not in SPECIALTIES:raise HTTPException(400,'Sezione o specialità non valida')
        if specialty=='Bungee Dance' and section!='Assolo':raise HTTPException(400,'Questa specialità è ammessa solo in Assolo')
        if p.get('category') not in AGES or p.get('level') not in LEVELS:raise HTTPException(400,'Categoria o livello non valido')
        athletes=p.get('athletes');expected=1 if section=='Assolo' else 2
        if not isinstance(athletes,list) or len(athletes)!=expected:raise HTTPException(400,'Inserisci i dati di ogni atleta')
        low,high=AGE_RANGES[p['category']]
        for a in athletes:
            if not isinstance(a,dict) or not str(a.get('name','')).strip() or not a.get('dob'):raise HTTPException(400,'Nome e data di nascita sono obbligatori per ogni atleta')
            try:born=date.fromisoformat(a['dob'])
            except (TypeError,ValueError):raise HTTPException(400,'Data di nascita non valida')
            if born>EVENT_DATE:raise HTTPException(400,'La data di nascita non può essere successiva alla gara')
            years=EVENT_DATE.year-born.year-((EVENT_DATE.month,EVENT_DATE.day)<(born.month,born.day))
            if not low<=years<=high:raise HTTPException(400,'La data di nascita non corrisponde alla categoria selezionata')
        total+=60 if section=='Assolo' else 80
    saved=[];receipt_path=''
    for i,music in enumerate(music_files):
        if not music.filename or Path(music.filename).suffix.lower()!='.mp3':raise HTTPException(400,'Sono ammessi esclusivamente file MP3')
        data=await music.read()
        if not data or len(data)>MAX_MUSIC:raise HTTPException(400,'Il file MP3 è vuoto o supera 20 MB')
        temp=BASE/('_check_'+secrets.token_hex(8)+'.mp3')
        try:temp.write_bytes(data);duration=MP3(temp).info.length
        except:raise HTTPException(400,'Uno dei file caricati non è un MP3 valido')
        finally:temp.unlink(missing_ok=True)
        if duration>MAX_MUSIC_SECONDS:raise HTTPException(400,'La musica non può superare 2 minuti e 40 secondi')
        name=secrets.token_hex(16)+'.mp3';path='music/'+name;upload(path,data,'audio/mpeg');saved.append(path);performances[i]['music_file']=name
    if receipt and receipt.filename:
        ext=Path(receipt.filename).suffix.lower()
        if ext not in ALLOWED:raise HTTPException(400,'Formato ricevuta non ammesso')
        data=await receipt.read()
        if len(data)>MAX_UPLOAD:raise HTTPException(400,'La ricevuta supera 8 MB')
        receipt_path='receipts/'+secrets.token_hex(16)+ext;upload(receipt_path,data,'application/octet-stream')
    item={'created':datetime.now().isoformat(timespec='minutes'),'kind':kind,'school':school,'contact':contact,'email':email,'phone':phone,'athlete_names':athlete_names,'performances':performances,'amount':total,'payment_method':payment_method,'receipt':receipt_path,'notes':notes,'status':'Da verificare'}
    try:rid=insert(item)
    except:
        for path in saved:delete_storage(path)
        if receipt_path:delete_storage(receipt_path)
        raise
    return templates.TemplateResponse('success.html',{'request':request,'rid':rid,'total':total,'sent':False})


@app.get('/iscrizione-accademiche',response_class=HTMLResponse)
def academic_page(request:Request):
    return templates.TemplateResponse('accademiche.html', {
        'request':request,
        'disciplines':ACADEMIC_DISCIPLINES,
        'sections':ACADEMIC_SECTIONS,
        'ages':AGES
    })

@app.post('/iscrizione-accademiche')
async def academic_register(
    request:Request,
    kind:str=Form(...),
    school:str=Form(''),
    contact:str=Form(...),
    email:str=Form(...),
    phone:str=Form(...),
    discipline:str=Form(...),
    section:str=Form(...),
    category:str=Form(...),
    choreography:str=Form(''),
    dancers:str=Form(...),
    notes:str=Form(''),
    privacy:str=Form(...),
    rules:str=Form(...),
    receipt:UploadFile|None=File(None),
    music:UploadFile|None=File(...)
):
    if privacy!='yes' or rules!='yes':
        raise HTTPException(400,'Consensi obbligatori mancanti')
    if kind not in ('Scuola','Ballerino singolo'):
        raise HTTPException(400,'Tipologia non valida')
    if discipline not in ACADEMIC_DISCIPLINES or section not in ACADEMIC_SECTIONS or category not in AGES:
        raise HTTPException(400,'Disciplina, sezione o categoria non valida')
    dancer_names=[name.strip() for name in dancers.splitlines() if name.strip()]
    if not dancer_names:
        raise HTTPException(400,'Inserisci i nomi dei danzatori')
    required_counts={'Assolo':(1,1),'Duo':(2,2),'Piccolo gruppo':(3,6),'Medio gruppo':(7,10),'Grande gruppo':(11,None)}
    minimum,maximum=required_counts[section]
    if len(dancer_names)<minimum or (maximum is not None and len(dancer_names)>maximum):
        limit=f'{minimum}' if maximum==minimum else (f'{minimum}-{maximum}' if maximum is not None else f'almeno {minimum}')
        raise HTTPException(400,f'La sezione {section} richiede {limit} danzatori; ne hai indicati {len(dancer_names)}')
    if not music or not music.filename or Path(music.filename).suffix.lower()!='.mp3':
        raise HTTPException(400,'Carica la base musicale in formato MP3')
    music_data=await music.read()
    if not music_data or len(music_data)>MAX_MUSIC:
        raise HTTPException(400,'Il file MP3 è vuoto o supera 20 MB')
    temp=BASE/('_check_'+secrets.token_hex(8)+'.mp3')
    try:
        temp.write_bytes(music_data)
        duration=MP3(temp).info.length
    except:
        raise HTTPException(400,'Il file caricato non è un MP3 valido')
    finally:
        temp.unlink(missing_ok=True)
    max_duration=ACADEMIC_MAX_SECONDS[section]
    if duration>max_duration:
        minutes,seconds=divmod(max_duration,60)
        limit=f'{minutes} minuti' if seconds==0 else f'{minutes} minuti e {seconds} secondi'
        raise HTTPException(400,f'La musica per la sezione {section} non può superare {limit}')
    music_name=secrets.token_hex(16)+'.mp3'
    music_path='music/'+music_name
    upload(music_path,music_data,'audio/mpeg')
    receipt_path=''
    if receipt and receipt.filename:
        ext=Path(receipt.filename).suffix.lower()
        if ext not in ALLOWED:
            raise HTTPException(400,'Formato ricevuta non ammesso')
        data=await receipt.read()
        if not data or len(data)>MAX_UPLOAD:
            raise HTTPException(400,'La ricevuta è vuota o supera 8 MB')
        receipt_path='receipts/'+secrets.token_hex(16)+ext
        upload(receipt_path,data,'application/octet-stream')
    item={
        'created':datetime.now().isoformat(timespec='minutes'),
        'kind':kind,
        'school':school,
        'contact':contact,
        'email':email,
        'phone':phone,
        'athlete_names':dancers,
        'performances':[{
            'section':section,
            'specialty':discipline,
            'category':category,
            'level':'',
            'choreography':choreography,
            'athletes':[{'name':name} for name in dancer_names],
            'music_file':music_name
        }],
        'amount':(60 if section=='Assolo' else 80 if section=='Duo' else 'Da definire secondo le istruzioni della segreteria'),
        'payment_method':'Secondo istruzioni della segreteria',
        'receipt':receipt_path,
        'notes':notes,
        'status':'Da verificare',
        'discipline_group':'Danze Accademiche'
    }
    try:
        rid=insert(item)
    except:
        delete_storage(music_path)
        if receipt_path: delete_storage(receipt_path)
        raise
    return templates.TemplateResponse('success.html', {
        'request':request,'rid':rid,'total':(60 if section=='Assolo' else 80 if section=='Duo' else 'Da definire'),'sent':False
    })

@app.get('/scarica-ricevuta/{filename}')
def download_receipt(filename:str,password:str):
    expected=os.getenv('ADMIN_PASSWORD')
    if not expected or not secrets.compare_digest(password,expected):
        raise HTTPException(401,'Accesso non autorizzato')
    safe=Path(filename).name
    rows=rows_from_db()
    allowed={Path(str(r.get('receipt',''))).name for r in rows if r.get('receipt')}
    if safe not in allowed:
        raise HTTPException(404,'Ricevuta non trovata')
    row_path=next(r.get('receipt') for r in rows if Path(str(r.get('receipt',''))).name==safe)
    data=download(row_path)
    return Response(data,media_type='application/octet-stream',
        headers={'Content-Disposition':f'attachment; filename="{safe}"'})

@app.get('/ascolta-musica/{filename}')
def listen(filename:str,password:str):
    expected=os.getenv('ADMIN_PASSWORD')
    if not expected or not secrets.compare_digest(password,expected):raise HTTPException(401,'Accesso non autorizzato')
    return Response(download('music/'+Path(filename).name),media_type='audio/mpeg')
@app.post('/scarica-musica/{filename}')
def download_music(filename:str,password:str=Form(...)):
    expected=os.getenv('ADMIN_PASSWORD')
    if not expected or not secrets.compare_digest(password,expected):raise HTTPException(401,'Accesso non autorizzato')
    safe=Path(filename).name
    return Response(download('music/'+safe),media_type='audio/mpeg',headers={'Content-Disposition':f'attachment; filename="{safe}"'})
@app.get('/gestione',response_class=HTMLResponse)
def login_page(request:Request):return templates.TemplateResponse('login.html',{'request':request})
@app.post('/gestione',response_class=HTMLResponse)
def admin(request:Request,password:str=Form(...)):
    expected=os.getenv('ADMIN_PASSWORD')
    if not expected or not secrets.compare_digest(password,expected):raise HTTPException(401,'Password non corretta o ADMIN_PASSWORD non configurata')
    rows=rows_from_db()
    for r in rows:
        r['discipline_group'] = r.get('discipline_group') or 'Acrobatica Aerea'
    aerial=[r for r in rows if r['discipline_group']=='Acrobatica Aerea']
    academic=[r for r in rows if r['discipline_group']=='Danze Accademiche']
    return templates.TemplateResponse('admin.html',{'request':request,'rows':rows,'aerial_rows':aerial,'academic_rows':academic,'password':password})
