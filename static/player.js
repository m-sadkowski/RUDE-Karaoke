
const $=id=>document.getElementById(id)
const audio=new KaraokeMix()
const lights=new StageLights($('lights'))
const pct=value=>value.toLocaleString('pl-PL',{maximumFractionDigits:1})+'%'
let tracks=[],song,stream,context,analyser,buffer,playing=false,points=0,seen=new Set(),last=-2,live=null
let playerName='',rankingRequest=0
async function ranking(){
 const request=++rankingRequest
 const all=$('scope').value==='all'
 const list=$('ranks')
 try{
  const response=await fetch('/scores'+(all?'':'?track='+song.id))
  if(!response.ok)throw Error()
  const rows=await response.json()
  if(request!==rankingRequest)return
  list.replaceChildren()
  if(!rows.length)list.textContent='Pierwszy wynik pojawi się po zakończeniu piosenki.'
  rows.forEach((row,index)=>{
   const item=document.createElement('li')
   const player=document.createElement('div')
   player.textContent=row.name
   const info=document.createElement('small')
   info.textContent=(all?row.title+' · ':'')+new Date(row.played.replace(' ','T')+'Z').toLocaleDateString('pl-PL')
   player.append(info)
   const score=document.createElement('b')
   score.textContent=row.grade+' · '+pct(row.percent)
   const raw=document.createElement('small')
   raw.textContent=row.points+' pkt'
   score.append(raw)
   item.append(String(index+1)+'.',player,score)
   list.append(item)
  })
 }catch{if(request===rankingRequest)list.textContent='Nie udało się wczytać rankingu.'}
}
$('scope').onchange=ranking
const clock=t=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0')
function stop(){
 clearEffects()
 audio.pause()
 analyser?.disconnect()
 analyser=null
 stream?.getTracks().forEach(t=>t.stop())
 stream=null
 live=null
 playbackButtons()
}
function reset(){
 playerName=''
 $('name').disabled=false
 $('name').value=''
 $('result').textContent=''
 points=0
 seen.clear()
 $('score').textContent='0 pkt'
 playbackButtons()
 performanceView(false)
}
function choose(track){
 stop()
 song=track
 $('coverStatus').textContent=track.coverStyle==='poster'?'Użyto grafiki zastępczej. Możesz ponowić generowanie.':''
 lights.ctx.clearRect(0,0,lights.canvas.width,lights.canvas.height)
 lights.energy=0
 search.value=''
 const saved=JSON.parse(localStorage.getItem(song.id)||'null')
 if(saved&&saved.revision===song.revision){song.lines=saved.lines;$('shift').value=saved.shift}
 else $('shift').value=0
 $('verse').replaceChildren(...song.lines.map((l,i)=>new Option((i+1)+' · '+l[0][0],i)))
 $('verse').onchange()
 $('seek').max=song.duration
 amplitudes=[]
 paintWave(true)
 audio.load(track,loadWave)
 reset()
 last=-2
 show(false)
 present()
 ranking()
}
function show(form){
 stop()
 $('player').hidden=form
 $('upload').hidden=!form
 $('actions').hidden=form
 $('cancel').hidden=!tracks.length
}
async function load(id){
 tracks=await (await fetch('/library')).json()
 if(tracks.length)choose(tracks.find(track=>track.id===id)||tracks[0])
 else show(true)
}
$('add').onclick=()=>{
 show(true)
 updateBatch()
}
$('cancel').onclick=async()=>{
 const completed=items.find(item=>item.done)
 if(completed){
  const ready=tracks.find(track=>track.id===completed.done)
  if(ready)choose(ready)
  else await load(completed.done)
 }else{show(false);present()}
}
const search=$('library'),matches=$('matches')
const coverURL=track=>'url("/cover/'+track.id+'?v='+track.cover+'")'
const fallbackPalette=['#ffda24','#ff5093']
function trackParts(track){
 const split=track.title.match(/^(.+?)\s+[-–—]\s+(.+)$/)
 return split?{artist:split[1],title:split[2]}:{artist:'',title:track.title}
}
function normalizeTitle(value){
 return value.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replaceAll('ł','l')
}
function fitPoster(){
 const title=$('songTitle')
 const wrapper=$('posterText')
 if(!wrapper.clientWidth)return
 title.style.overflowWrap='normal'
 const available=wrapper.clientHeight*.57
 let low=11,high=Math.ceil(Math.min(140,$('poster').clientWidth*.12))
 while(low<high){
  const size=Math.ceil((low+high)/2)
  title.style.fontSize=size+'px'
  if(title.scrollWidth>title.clientWidth+1||title.offsetHeight>available)high=size-1
  else low=size
 }
 title.style.fontSize=low+'px'
 if(low===11)title.style.overflowWrap='anywhere'
}
new ResizeObserver(fitPoster).observe($('poster'))
document.fonts.ready.then(fitPoster)
function present(){
 const {artist,title}=trackParts(song)
 const palette=song.palette||fallbackPalette
 $('deck').style.setProperty('--paper',palette[0])
 $('deck').style.setProperty('--sleeve',song.cover?coverURL(song):'none')
 $('poster').classList.toggle('illustrated',!!song.cover)
 $('artist').textContent=artist
 $('songTitle').textContent=title
 $('songTitle').title=song.title
 $('playingTitle').textContent=song.title
 $('duration').textContent=clock(song.duration)
 fitPoster()
 if(!reducedMotion.matches)$('posterText').animate([{opacity:0,transform:'translateX(-12px)'},{opacity:1,transform:'none'}],{duration:280})
 filterList()
}
function filterList(){
 const terms=normalizeTitle(search.value.trim()).split(/\s+/)
 const order=$('sortOrder').value
 const filtered=tracks.filter(track=>terms.every(term=>normalizeTitle(track.title).includes(term)))
 if(order==='length')filtered.sort((a,b)=>a.duration-b.duration)
 if(order==='artist'||order==='title'){
  filtered.sort((a,b)=>trackParts(a)[order].localeCompare(trackParts(b)[order],'pl',{numeric:true}))
 }
 $('total').textContent=search.value?filtered.length+' / '+tracks.length:tracks.length
 $('shuffle').hidden=tracks.length<2
 const fragment=document.createDocumentFragment()
 for(const track of filtered){
  const current=track.id===song?.id
  const {artist,title}=trackParts(track)
  const button=document.createElement('button')
  button.className='trackRow'
  button.title=track.title
  button.setAttribute('aria-current',String(current))
  const art=document.createElement('span')
  art.className='art'
  if(track.cover)art.style.background='center / cover '+coverURL(track)
  else{
   const cover=parseInt(track.id.slice(0,4),16)%9
   art.style.backgroundPosition=(cover%3*49+1)+'% '+(Math.floor(cover/3)*49+1)+'%'
  }
  const info=document.createElement('span')
  info.className='trackInfo'
  const name=document.createElement('b')
  name.textContent=title
  info.append(name)
  if(artist){
   const by=document.createElement('small')
   by.textContent=artist
   info.append(by)
  }
  button.append(art,info)
  if(current)button.append(document.querySelector('.eyebrow .meter').cloneNode(true))
  else{
   const duration=document.createElement('time')
   duration.textContent=clock(track.duration)
   button.append(duration)
  }
  button.onclick=()=>pick(track)
  fragment.append(button)
 }
 if(!filtered.length){
  const empty=document.createElement('p')
  empty.textContent='Brak pasujących utworów'
  fragment.append(empty)
 }
 matches.replaceChildren(fragment)
}
function pick(track){
 if(!track)return
 if(track.id!==song.id)choose(track)
 search.blur()
 if(matchMedia('(max-width:990px)').matches)$('deck').scrollIntoView({block:'start'})
}
search.oninput=filterList
search.onkeydown=event=>{
 if(event.key==='Enter'||event.key==='ArrowDown'){
  event.preventDefault()
  const first=matches.querySelector('button')
  if(event.key==='Enter')first?.click()
  else first?.focus()
 }
}
matches.onkeydown=event=>{
 if(event.key==='ArrowUp'||event.key==='ArrowDown'){
  event.preventDefault()
  if(event.key==='ArrowUp')(event.target.previousElementSibling||search).focus()
  else event.target.nextElementSibling?.focus()
 }
}
$('shuffle').onclick=()=>{
 const remaining=tracks.filter(track=>track.id!==song.id)
 search.value=''
 pick(remaining[Math.floor(Math.random()*remaining.length)])
 matches.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'})
}
$('sort').onclick=()=>{
 $('sort').hidden=true
 $('sortOrder').hidden=false
 $('sortOrder').focus()
 $('sortOrder').showPicker?.()
}
$('sortOrder').onchange=filterList
$('sortOrder').onblur=()=>{
 $('sortOrder').hidden=true
 $('sort').hidden=false
}
$('settingsBtn').onclick=()=>$('settings').showModal()
$('openRanks').onclick=()=>{
 $('rankTitle').textContent=song.title
 $('board').showModal()
 ranking()
}
for(const button of document.querySelectorAll('.dismiss')){
 button.onclick=()=>button.closest('dialog').close()
}
for(const dialog of document.querySelectorAll('dialog')){
 dialog.addEventListener('click',event=>{
  if(event.target!==dialog||document.body.classList.contains('results'))return
  const rect=dialog.getBoundingClientRect()
  if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)dialog.close()
 })
}
$('name').onkeydown=event=>{
 if(event.key==='Enter')play(true)
}
for(const id of ['volume','vocal']){
 const range=$(id)
 range.oninput=()=>{
  const value=Number(range.value)
  audio[id]=value/100
  range.nextElementSibling.textContent=value+'%'
  range.setAttribute('aria-valuetext',value+'%')
  if(id==='vocal')$('mode').value=value===100?'original':value===0?'karaoke':'mix'
  localStorage.setItem('rude.'+id,range.value)
 }
 range.value=localStorage.getItem('rude.'+id)??range.value
 range.oninput()
}
function playbackButtons(){
 const active=!audio.paused
 $('listen').classList.toggle('pausedIcon',active)
 const listenLabel=active?'Pauza':playerName?'Wznów śpiewanie':'Odsłuch'
 $('listen').title=listenLabel
 $('listen').setAttribute('aria-label',listenLabel)
 $('singLabel').textContent=active&&stream?'Pauza':playerName?'Wznów':'Śpiewaj'
 $('sing').querySelector('i').className=active&&stream?'icon-pause':'icon-mic'
}
function performanceView(active){
 $('poster').hidden=active
 $('performance').hidden=!active
 document.body.classList.toggle('performing',active)
 if(active)fitLyrics()
 else fitPoster()
}

$('editTitle').onclick=()=>{
 $('renameError').textContent=''
 $('newTitle').value=song.title
 $('rename').showModal()
 $('newTitle').select()
}
$('cancelTitle').onclick=()=>$('rename').close()
$('renameForm').onsubmit=async event=>{
 event.preventDefault()
 const track=song
 const title=$('newTitle').value.trim()
 if(!title){$('renameError').textContent='Wpisz tytuł.';return}
 $('saveTitle').disabled=true
 try{
  const response=await fetch('/library/'+track.id,{method:'PATCH',headers:{'X-Karaoke':'1','Content-Type':'application/json'},body:JSON.stringify({title})})
  const data=await response.json().catch(()=>({}))
  if(!response.ok)throw Error(data.error||'Nie udało się zapisać tytułu. Uruchom ponownie Karaoke.cmd.')
  track.title=data.title
  present()
  $('rename').close()
  ranking()
 }catch(error){$('renameError').textContent=error.message}
 finally{$('saveTitle').disabled=false}
}
$('mode').onchange=()=>{
 $('vocal').value=$('mode').value==='original'?100:0
 $('vocal').oninput()
}
$('newCover').onclick=async()=>{
 const track=song
 const status=$('coverStatus')
 status.textContent='Wymyślam i renderuję mema…'
 $('newCover').disabled=true
 try{
  const response=await fetch('/cover/'+track.id,{method:'POST',headers:{'X-Karaoke':'1'}})
  const data=await response.json()
  if(!response.ok)throw Error(data.error||'Błąd generowania okładki.')
  Object.assign(track,data)
  if(song===track){present();status.textContent='Zapisano nową okładkę.'}
 }catch(err){if(song===track)status.textContent=err.message}
 finally{$('newCover').disabled=false}
}
$('verse').onchange=()=>$('start').value=song.lines[+$('verse').value][0][1]
function persist(){
 localStorage.setItem(song.id,JSON.stringify({revision:song.revision,shift:$('shift').value,lines:song.lines}))
}
$('shift').onchange=persist
$('save').onclick=()=>{
 const i=+$('verse').value,l=song.lines[i],t=+$('start').value
 const delta=t-l[0][1]
 if(t<0||t<=(song.lines[i-1]?.[0][1]??-1)||l.at(-1)[2]+delta>(song.lines[i+1]?.[0][1]??song.duration)){
  alert('Wybierz czas między sąsiednimi wersami.')
  return
 }
 for(const word of l){word[1]+=delta;word[2]+=delta}
 persist()
}
let items=[]
let sending=false
let polling=false
let reading=false
const linkBox=$('urls')
const report=$('linkReport')
const inQueue=item=>item.queued&&!item.done
const editable=item=>!item.queued
function updateBatch(){
 const draft=!$('youtube').hidden&&!!linkBox.value.trim()
 const waiting=items.filter(editable)
 const ready=waiting.filter(item=>item.input.value.trim())
 const running=items.filter(inQueue)
 const done=items.filter(item=>item.done)
 const errors=waiting.filter(item=>item.error)
 const active=sending||running.length>0
 const total=items.length
 $('batchCount').textContent=active||done.length||errors.length
  ?'Gotowe '+done.length+' z '+total+(errors.length?' · Błędy '+errors.length:'')
  :total?'Teksty '+ready.length+' z '+total:''
 $('batchBar').hidden=!active
 $('batchBar').value=(done.length*100+running.reduce((sum,item)=>sum+item.percent,0))/Math.max(total,1)
 $('batchNotice').textContent=sending?'Dodawanie utworów do kolejki…':
  running.length?'Możesz wrócić do śpiewania. Zostaw serwer karaoke włączony.':
  errors.length?'Ponów nieudane pozycje lub usuń je z listy. Gotowe utwory są już w bibliotece.':
  draft&&total?'Wczytaj nowe linki lub wyczyść pole adresów, aby uruchomić kolejkę.':''
 $('submit').disabled=reading||draft||active||!waiting.length||ready.length!==waiting.length
 $('submit').hidden=!total||(!waiting.length&&!active)
 $('submit').textContent=waiting.length>1?'Przygotuj wszystkie ('+waiting.length+')':
  errors.length?'Spróbuj ponownie':'Przygotuj karaoke'
 $('cancel').disabled=sending||reading
 $('cancel').hidden=!tracks.length&&!done.length
 $('cancel').textContent=done.length?'Otwórz bibliotekę':'Wróć'
 $('pickFiles').disabled=$('link').disabled=$('local').disabled=active||reading
 linkBox.disabled=active||reading
 $('readLinks').disabled=$('expandList').disabled=!draft||reading||active
 const mixed=linkBox.value.split(/\s+/).some(s=>/[?&]list=/.test(s)&&!/\/playlist\?/.test(s))
 $('expandList').hidden=!mixed
 $('readLinks').textContent=reading?'Wczytywanie…':mixed?'Dodaj tylko filmy':
  /\/playlist\?/.test(linkBox.value)?'Wczytaj playlistę':'Wczytaj linki'
 $('addText').textContent=running.length?'Kolejka · '+done.length+'/'+total:'Dodaj utwór'
 $('resync').disabled=active
}
function setItemStatus(item,state,message){
 item.card.dataset.state=state
 item.card.querySelector('small').textContent=message
}
function preview(item){
 const lines=item.input.value.split(/\r?\n/).map(line=>line.trim()).filter(Boolean)
 if(!lines.length)return
 const shown=lines.length>5?[...lines.slice(0,2),'…',...lines.slice(-2)]:lines
 item.preview.replaceChildren(...shown.map(line=>{
  const span=document.createElement('span')
  span.textContent=line
  return span
 }))
 item.input.hidden=true
 item.preview.hidden=false
}
function removeItem(item){
 lyricSearch.remove(item)
 items.splice(items.indexOf(item),1)
 item.card.remove()
}
function addEntry({file,url,title,duration,artist}){
 const card=$('entryTemplate').content.firstElementChild.cloneNode(true)
 const input=card.querySelector('textarea')
 const button=card.querySelector('.preview')
 const remove=card.querySelector('.remove')
 const item={file,url,card,input,preview:button,remove,percent:0}
 items.push(item)
 card.querySelector('b').textContent=title
 card.querySelector('b').title=title
 if(url){
  const ref=document.createElement('a')
  ref.href=url
  ref.className='videoRef'
  ref.target='_blank'
  ref.rel='noopener noreferrer'
  ref.textContent='YouTube · '+url.slice(-11)+(duration?' · '+clock(duration):'')+' ↗'
  card.querySelector('.findLyrics').before(ref)
 }
 input.setAttribute('aria-label','Tekst · '+title)
 button.setAttribute('aria-label','Edytuj tekst · '+title)
 button.title='Kliknij, aby edytować tekst'
 remove.setAttribute('aria-label','Usuń z listy · '+title)
 remove.onclick=()=>{removeItem(item);updateBatch()}
 button.onclick=()=>{
  button.hidden=true
  input.hidden=false
  input.focus()
 }
 input.oninput=event=>{
  lyricSearch.edited(item)
  item.error=''
  const lines=input.value.split(/\r?\n/).filter(line=>line.trim()).length
  setItemStatus(item,lines?'ready':'empty',lines?'Liczba wersów · '+lines+'   ·   Kliknij tekst, aby edytować':'Brak tekstu')
  if(event.inputType==='insertFromPaste')preview(item)
  updateBatch()
 }
 input.onblur=()=>preview(item)
 setItemStatus(item,'empty','Brak tekstu')
 $('cards').append(card)
 lyricSearch.add(item,title,artist,duration)
}
$('pickFiles').onclick=()=>$('file').click()
$('file').onchange=()=>appendFiles(Array.from($('file').files))
$('pickFiles').ondragover=event=>{
 event.preventDefault()
 $('pickFiles').classList.add('drag')
}
$('pickFiles').ondragleave=()=>$('pickFiles').classList.remove('drag')
$('pickFiles').ondrop=event=>{
 event.preventDefault()
 $('pickFiles').classList.remove('drag')
 if(!$('pickFiles').disabled)appendFiles(Array.from(event.dataTransfer.files))
}
function appendFiles(files){
 $('file').value=''
 if(!files.length)return
 for(const item of items.filter(item=>item.done))removeItem(item)
 for(const file of files){
  if(!items.some(item=>item.file?.name===file.name&&item.file.size===file.size&&item.file.lastModified===file.lastModified))addEntry({file,title:file.name})
 }
 updateBatch()
}
linkBox.oninput=()=>{report.textContent='';updateBatch()}
linkBox.onkeydown=event=>{
 if(event.key==='Enter'&&(event.ctrlKey||event.metaKey)){
  event.preventDefault()
  $('readLinks').click()
 }
}
$('readLinks').onclick=()=>readLinks(false)
$('expandList').onclick=()=>readLinks(true)
async function readLinks(expand){
 const links=linkBox.value.trim()
 if(!links||reading||sending||items.some(inQueue))return
 reading=true
 report.classList.remove('warning')
 report.textContent='Sprawdzanie linków i odczytywanie tytułów…'
 updateBatch()
 try{
  const response=await fetch('/youtube/preview',{
   method:'POST',headers:{'X-Karaoke':'1','Content-Type':'application/json'},
   body:JSON.stringify({links,expand})
  })
  const data=await response.json().catch(()=>({error:'Nie udało się odczytać listy. Sprawdź połączenie z serwerem RUDE.'}))
  if(!response.ok)throw Error(data.error||'Nie udało się odczytać linków.')
  const present=new Set(items.map(item=>item.url))
  const fresh=data.tracks.filter(track=>!present.has(track.url))
  const duplicates=data.duplicates+data.tracks.length-fresh.length
  if(fresh.length){
   for(const item of items.filter(item=>item.done))removeItem(item)
   for(const track of fresh)addEntry(track)
  }
  if(!data.errors.length||fresh.length)linkBox.value=''
  const notes=['Dodano '+fresh.length]
  if(duplicates)notes.push('Duplikaty · '+duplicates)
  if(data.skipped)notes.push('Pominięto '+data.skipped+' (niedostępne, na żywo lub ponad 15 minut)')
  report.classList.toggle('warning',!!data.errors.length||!fresh.length)
  report.textContent=notes.join('   /   ')+(data.errors.length?'\n'+data.errors.join('\n'):'')
 }catch(error){
  report.classList.add('warning')
  report.textContent=error.message
 }finally{reading=false;updateBatch()}
}
function failItem(item,message){
 item.queued=false
 item.find.disabled=false
 item.error=message
 item.input.disabled=item.preview.disabled=item.remove.disabled=false
 setItemStatus(item,'error',message)
}
async function monitorBatch(){
 if(polling)return
 polling=true
 try{
  do{
   const response=await fetch('/queue')
   if(!response.ok)throw Error('Brak połączenia z kolejką')
   const states=await response.json()
   for(const item of items.filter(inQueue)){
    const state=states[item.id]
    if(!state||state.error){
     item.id=null
     failItem(item,state?.error||'Przerwano analizę. Spróbuj ponownie.')
    }else if(state.done){
     item.done=state.done
     item.file=null
     item.remove.disabled=false
     setItemStatus(item,'done','✓ W bibliotece')
    }else{
     item.percent=state.percent
     setItemStatus(item,state.percent?'running':'queued',state.stage+' · '+state.percent+'%')
    }
   }
   const added=items.filter(item=>item.done&&!tracks.some(track=>track.id===item.done))
   if(added.length){
    const fresh=[]
    for(let i=0;i<added.length;i+=75){
     const ids=added.slice(i,i+75).map(item=>['id',item.done])
     const response=await fetch('/library?'+new URLSearchParams(ids))
     if(!response.ok)throw Error('Nie można odczytać biblioteki')
     fresh.push(...await response.json())
    }
    tracks=[...fresh,...tracks.filter(old=>!fresh.some(track=>track.id===old.id))]
    if(song)filterList()
    if(items.length===1&&!$('upload').hidden&&fresh.length){
     choose(tracks.find(track=>track.id===items[0].done))
     removeItem(items[0])
    }
   }
   updateBatch()
   if(items.some(inQueue))await new Promise(resolve=>setTimeout(resolve,1200))
  }while(items.some(inQueue))
 }catch{
  $('batchNotice').textContent='Przywracanie połączenia z kolejką…'
  setTimeout(monitorBatch,3000)
 }finally{polling=false}
}
async function submitBatch(){
 if($('submit').disabled||reading||sending||items.some(inQueue))return
 const batch=items.filter(editable)
 if(!batch.length||batch.some(item=>!item.input.value.trim()))return
 sending=true
 for(const item of items){
  lyricSearch.remove(item)
  item.find.disabled=true
  preview(item)
  item.remove.disabled=item.preview.disabled=item.input.disabled=true
 }
 updateBatch()
 for(const item of batch){
  item.error=''
  item.id??=crypto.randomUUID().replaceAll('-','')
  const body=new FormData()
  if(item.url)body.append('url',item.url)
  else body.append('song',item.file)
  body.append('text',item.input.value)
  setItemStatus(item,'running','Przesyłanie…')
  try{
   const response=await fetch('/queue/'+item.id,{method:'POST',headers:{'X-Karaoke':'1'},body})
   if(!response.ok){
    const info=await response.json().catch(()=>({}))
    throw Error(response.status===413?'Plik przekracza limit 150 MB.':info.error||'Błąd przesyłania (HTTP '+response.status+').')
   }
   item.queued=true
   setItemStatus(item,'queued','W kolejce')
  }catch(error){failItem(item,error.message)}
 }
 sending=false
 for(const item of items)item.remove.disabled=inQueue(item)
 updateBatch()
 monitorBatch()
}
function selectSource(link){
 $('files').hidden=link
 $('youtube').hidden=!link
 $('local').setAttribute('aria-pressed',String(!link))
 $('link').setAttribute('aria-pressed',String(link))
 updateBatch()
 if(link)linkBox.focus()
}
$('local').onclick=()=>selectSource(false)
$('link').onclick=()=>selectSource(true)
async function waitForAnalysis(label){
 let state
 do{
  await new Promise(resolve=>setTimeout(resolve,900))
  state=await (await fetch('/state')).json()
  if(state.error)throw Error(state.error)
  if(!state.stage)throw Error('Analiza została przerwana. Spróbuj ponownie.')
  label.textContent=state.stage+' · '+state.percent+'%'
 }while(!state.done)
 return state.done
}
$('resync').onclick=async()=>{
 stop()
 const label=$('syncStatus')
 const controls=Array.from(document.querySelectorAll('#deck button:enabled,#deck input:enabled,#settings button:enabled:not(.dismiss),#settings input:enabled,#settings select:enabled,#add,#openWheel,#collection button:enabled,#library'))
 controls.forEach(el=>el.disabled=true)
 label.textContent='Przygotowywanie analizy…'
 try{
  const response=await fetch('/resync/'+song.id,{method:'POST',headers:{'X-Karaoke':'1'}})
  if(!response.ok)throw Error('Nie można rozpocząć analizy. Sprawdź, czy inna analiza już trwa.')
  await load(await waitForAnalysis(label))
  label.textContent='Zapisano nową synchronizację.'
 }catch(error){label.textContent=error.message}
 finally{controls.forEach(el=>el.disabled=false)}
}
$('upload').onsubmit=e=>{
 e.preventDefault()
 submitBatch()
}
async function play(mic){
 if(playing)return
 if(!audio.paused){
  const pauseOnly=!!stream||!mic
  stop()
  if(pauseOnly)return
 }
 playing=true
 const track=song
 try{
  if(audio.ended)audio.currentTime=0
  if(mic){
   const name=$('name').value.trim()
   if(!name){
    $('name').value=''
    $('name').reportValidity()
    return
   }
   if(!playerName){
    playerName=name
    $('name').disabled=true
    $('result').textContent=''
    audio.currentTime=0
    points=0
    seen.clear()
    $('score').textContent='0 pkt'
   }
   const generation=audio.generation
   const micStream=await navigator.mediaDevices.getUserMedia({audio:{autoGainControl:false,noiseSuppression:false,echoCancellation:false}})
   if(track!==song||$('player').hidden||generation!==audio.generation){micStream.getTracks().forEach(t=>t.stop());return}
   stream=micStream
   context=audio.context
   await context.resume()
   if(stream!==micStream)return
   analyser=context.createAnalyser()
   analyser.fftSize=2048
   buffer=new Float32Array(analyser.fftSize)
   context.createMediaStreamSource(stream).connect(analyser)
  }
  if(!mic&&playerName)reset()
  if(!await audio.play())return
  performanceView(true)
  playbackButtons()
 }catch(err){
  stop()
  if(!seen.size){playerName='';$('name').disabled=false;playbackButtons()}
  alert('Sprawdź dostęp do mikrofonu i urządzenia audio. '+err.message)
 }
 finally{playing=false}
}
$('sing').onclick=()=>play(true)
const screenMode=document.body.classList
function fitLyrics(){
 const lyrics=$('lyrics')
 lyrics.style.fontSize=''
 if($('performance').hidden)return
 let size=parseFloat(getComputedStyle(lyrics).fontSize)
 while(lyrics.scrollHeight>lyrics.clientHeight+1&&size>12){
  size-=2
  lyrics.style.fontSize=size+'px'
 }
}
window.addEventListener('resize',fitLyrics)
function leaveTV(){
 screenMode.remove('tv')
 fitLyrics()
 if(document.fullscreenElement)document.exitFullscreen().catch(()=>{})
}
document.addEventListener('fullscreenchange',()=>{
 if(!document.fullscreenElement){
  screenMode.remove('tv')
  fitLyrics()
 }
})
$('tv').onclick=async()=>{
 if(playing)return
 if(!playerName&&!$('name').value.trim()){
  $('name').value=''
  $('name').reportValidity()
  return
 }
 if(!audio.paused&&!stream)stop()
 screenMode.add('tv')
 performanceView(true)
 try{await document.documentElement.requestFullscreen()}catch{
  // Use the entire browser viewport when native fullscreen is unavailable.
 }
 if(audio.paused)await play(true)
 if(!stream){leaveTV();performanceView(false)}
}
$('again').onclick=()=>$('board').close()
$('board').onclose=()=>{
 if(!screenMode.contains('results'))return
 screenMode.remove('results')
 leaveTV()
 audio.currentTime=0
 reset()
 $('name').focus()
}
document.addEventListener('keydown',async event=>{
 if(!screenMode.contains('tv'))return
 if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key)){
  event.preventDefault()
  const id=['ArrowLeft','ArrowRight'].includes(event.key)?'vocal':'volume'
  const range=$(id)
  range.value=+range.value+(['ArrowLeft','ArrowDown'].includes(event.key)?-5:5)
  range.oninput()
  $('mixNotice').textContent=(id==='vocal'?'Wokal ':'Głośność ')+range.value+'%'
  $('mixNotice').getAnimations().forEach(a=>a.cancel())
  $('mixNotice').animate([{opacity:1},{opacity:1,offset:.7},{opacity:0}],{duration:1250})
  return
 }
 if(event.repeat)return
 if(event.key==='Escape')leaveTV()
 if(event.code==='Space'){
  event.preventDefault()
  if(playing)return
  const resuming=audio.paused
  await play(true)
  if(resuming&&!stream)leaveTV()
 }
})
$('listen').onclick=()=>play(!!playerName)
$('restart').onclick=()=>{stop();audio.currentTime=0;reset();$('name').focus()}
$('seek').oninput=()=>{
 clearEffects()
 audio.currentTime=+$('seek').value
 performanceView(audio.currentTime>0||!!playerName||!audio.paused)
}
audio.onended=async()=>{
 const entry={name:playerName,track:song.id,points}
 const scored=!!stream&&playerName
 stop()
 reset()
 if(!scored){audio.currentTime=0;return}
 screenMode.remove('tv')
 screenMode.add('results')
 fitLyrics()
 $('scope').value='song'
 $('ranks').scrollTop=0
 $('rankTitle').textContent=song.title
 document.querySelectorAll('dialog[open]').forEach(dialog=>{if(dialog!==$('board'))dialog.close()})
 if(!$('board').open)$('board').showModal()
 $('again').focus({preventScroll:true})
 window.scrollTo(0,0)
 $('score').textContent=entry.points+' / '+song.notes.length*10+' pkt'
 $('result').textContent=entry.name+' · '+entry.points+' pkt'
 try{
  const response=await fetch('/scores',{method:'POST',headers:{'Content-Type':'application/json','X-Karaoke':'1'},body:JSON.stringify(entry)})
  if(!response.ok)throw Error()
  const rating=await response.json()
  if(!screenMode.contains('results')||song.id!==entry.track)return
  const badge=document.createElement('strong')
  badge.textContent=rating.grade
  $('result').replaceChildren(badge,entry.name+' · '+pct(rating.percent)+' · '+entry.points+' pkt')
  await ranking()
 }catch{$('result').textContent+=' · Nie udało się zapisać wyniku.'}
}
function pitch(){
 analyser.getFloatTimeDomainData(buffer)
 const size=1024,rate=context.sampleRate
 let energy=0
 for(let i=0;i<size;i++)energy+=buffer[i]**2
 if(energy/size<.00004)return null
 let best=0,lag=0,previous=0
 for(let d=Math.floor(rate/650);d<=Math.min(1024,rate/75);d++){
  let sum=0,power=0
  for(let i=0;i<size;i+=2){
   const a=buffer[i],b=buffer[i+d]
   sum+=2*a*b
   power+=a*a+b*b
  }
  const value=sum/power
  if(value>best){best=value;lag=d}
  if(previous>value&&previous>.87)break
  previous=value
 }
 return best>.67?69+12*Math.log2(rate/(440*lag)):null
}
const canvas=$('graph'),g=canvas.getContext('2d')
const wave=$('waveform')
const waveBrush=wave.getContext('2d')
let amplitudes=[],paintedPosition=-1
function paintWave(force=false){
 const width=wave.clientWidth
 if(!width||!song)return
 const ratio=audio.currentTime/song.duration
 const position=Math.round(width*ratio)
 if(position===paintedPosition&&!force)return
 paintedPosition=position
 const height=wave.clientHeight
 const scale=Math.min(2,window.devicePixelRatio)
 wave.width=Math.round(width*scale)
 wave.height=Math.round(height*scale)
 waveBrush.setTransform(scale,0,0,scale,0,0)
 const count=Math.floor(width/4)
 for(let bar=0;bar<count;bar++){
  const start=Math.floor(amplitudes.length*bar/count)
  const end=Math.floor(amplitudes.length*(bar+1)/count)
  let peak=0
  for(let i=start;i<end;i++)peak=Math.max(peak,amplitudes[i])
  const length=Math.max(3,peak*height*.9)
  const x=bar*width/count
  waveBrush.fillStyle=x<position?'#ffda24':'#85857d'
  waveBrush.fillRect(x,(height-length)/2,2.4,length)
 }
 waveBrush.fillStyle='#ffda24'
 waveBrush.fillRect(Math.min(width-2,position),0,2,height)
}
new ResizeObserver(()=>paintWave(true)).observe(wave)
function loadWave(decoded){
 const samples=decoded.getChannelData(0)
 const step=Math.ceil(samples.length/1500)
 const peaks=[]
 for(let start=0;start<samples.length;start+=step){
  let power=0
  for(let j=start;j<Math.min(start+step,samples.length);j+=16)power+=samples[j]**2
  peaks.push(Math.sqrt(power/step))
 }
 const max=Math.max(.001,...peaks)
 amplitudes=peaks.map(level=>level/max)
 paintWave(true)
}

canvas.height=180
const sparks=$('sparks'),brush=sparks.getContext('2d'),callout=$('callout')
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)')
const hits=new Set()
let cursor=-1,fragment=[],streak=0,particles=[],lastReaction=-Infinity
function clearEffects(){
 cursor=-1
 fragment=[]
 streak=0
 hits.clear()
 lastReaction=-Infinity
 particles=[]
 brush.clearRect(0,0,sparks.width,sparks.height)
 callout.getAnimations().forEach(animation=>animation.cancel())
 callout.textContent=''
}
function burst(x,y,color,start,fountain){
 const count=fountain?52:42
 const scale=screenMode.contains('tv')?sparks.height/375:1
 for(let i=0;i<count;i++){
  const angle=fountain?-Math.PI/2+(Math.random()-.5)*1.25:2*Math.PI*i/count
  const speed=(fountain?320:170)*(.45+.55*Math.random())*scale
  particles.push({x,y,vx:Math.cos(angle)*speed,vy:Math.sin(angle)*speed,
   color:i%5?color:'#fffde5',birth:start+Math.random()*(fountain?480:50),
   life:.45+Math.random()*.55,gravity:(fountain?470:165)*scale})
 }
}
function celebrate(level){
 const colors=['#ff958d','#ffc484','#bcfa7c','#6deaff','#ff87d8','#ffda71']
 callout.textContent=['Słabo…','Cienko!','Super!','WOW!','Zajebiście!','Petarda!'][level]
 callout.style.color=colors[level]
 const frames=reducedMotion.matches?[{opacity:1},{opacity:1,offset:.8},{opacity:0}]:[
  {transform:'scale(.64) rotate(-5deg)',opacity:0},
  {transform:'scale(1.13) rotate(2deg)',opacity:1,offset:.16},
  {transform:'scale(1)',opacity:1,offset:.36},
  {opacity:1,offset:.76},{transform:'translateY(-8px)',opacity:0}]
 callout.getAnimations().forEach(animation=>animation.cancel())
 callout.animate(frames,{duration:1100,fill:'forwards'})
 if(level<2||reducedMotion.matches)return
 sparks.width=sparks.clientWidth
 sparks.height=sparks.clientHeight
 const now=performance.now()
 const unit=screenMode.contains('tv')?sparks.height/375:1
 for(const side of [.08,.92]){
  const x=sparks.width*side
  burst(x,190*unit,'#ffce60',now,true)
  if(level>=3)burst(x,92*unit,colors[level],now+(side<.5?0:160),false)
  if(level>=4)burst(sparks.width*(side<.5?.24:.76),65*unit,'#72eeff',now+320,false)
  if(level===5)burst(x,145*unit,'#ff79ba',now+540,false)
 }
}
function drawSparks(now){
 if(!particles.length)return
 brush.clearRect(0,0,sparks.width,sparks.height)
 particles=particles.filter(p=>now-p.birth<p.life*1000)
 brush.globalCompositeOperation='lighter'
 brush.lineCap='round'
 for(const p of particles){
  const age=(now-p.birth)/1000
  if(age<0)continue
  const x=p.x+p.vx*age,y=p.y+p.vy*age+p.gravity*age*age/2
  brush.globalAlpha=(1-age/p.life)*(.8+.2*Math.cos(age*48))
  brush.strokeStyle=p.color
  brush.lineWidth=screenMode.contains('tv')?Math.max(2,sparks.height/250):2
  brush.beginPath()
  brush.moveTo(x,y)
  brush.lineTo(x-p.vx*.045,y-(p.vy+p.gravity*age)*.045)
  brush.stroke()
 }
}
function judge(time){
 const notes=song.notes
 if(cursor<0){
  cursor=0
  while(cursor<notes.length&&notes[cursor][0]<time-.08)cursor++
 }
 // Wait until the microphone matching window for each note has closed.
 while(cursor<notes.length&&notes[cursor][0]<time-.035){
  const s=notes[cursor++][0]
  fragment.push(s)
  const gap=(notes[cursor]?.[0]??Infinity)-s
  if(s-fragment[0]<1.1&&gap<.65)continue
  if(fragment.length>=5){
   const accuracy=fragment.filter(t=>hits.has(t)).length/fragment.length
   streak=accuracy>=.6?streak+1:0
   const level=streak?Math.min(5,1+streak):Number(accuracy>=.25)
   if(s-lastReaction>=1.05){
    celebrate(level)
    lastReaction=s
   }
  }
  fragment=[]
  if(gap>1.5)streak=0
 }
}
function draw(){
 requestAnimationFrame(draw)
 if(!song||$('player').hidden)return
 const t=audio.currentTime,at=t-(+$('shift').value)
 $('seek').value=t
 const elapsed=clock(t)
 if($('elapsed').textContent!==elapsed)$('elapsed').textContent=elapsed
 paintWave()
 if($('performance').hidden)return
 if(!reducedMotion.matches)lights.paint(audio,song.palette||fallbackPalette)
 const index=song.lines.findLastIndex(l=>l[0][1]<=at)
 if(index!==last){
  last=index
  $('now').replaceChildren()
  for(const [w] of song.lines[index]||[]){
   const span=document.createElement('span')
   span.textContent=w+' '
   $('now').append(span)
  }
  if(index<0)$('now').textContent='Wejście za '+Math.ceil(song.lines[0][0][1]-at)+' s'
  $('next').textContent=song.lines[index+1]?.map(w=>w[0]).join(' ')||''
  fitLyrics()
 }
 if(index<0)$('now').textContent='Wejście za '+Math.ceil(song.lines[0][0][1]-at)+' s'
 song.lines[index]?.forEach(([,a,b],i)=>{
  $('now').children[i].style.setProperty('--fill',Math.max(0,Math.min(100,100*(at-a)/Math.max(.05,b-a)))+'%')
 })
 const width=canvas.clientWidth
 if(canvas.width!==width)canvas.width=width
 if(canvas.height!==canvas.clientHeight)canvas.height=canvas.clientHeight
 g.setTransform(1,0,0,canvas.height/180,0,0)
 const x=width*.22,y=n=>165-(n-38)*3.6
 g.clearRect(0,0,width,180)
 g.fillStyle='#ffffff18'
 for(let i=15;i<180;i+=30)g.fillRect(0,i,width,1)
 g.fillStyle='#ded9ef'
 g.fillRect(x,0,2,180)
 if(stream&&!audio.paused)live=pitch()
 const time=t-(+$('delay').value)/1000
 for(const [s,n] of song.notes){
  if(s<t-1)continue
  if(s>t+4)break
  if(live!==null&&Math.abs(time-s)<.035){
   const diff=Math.abs(live-n)
   const distance=Math.abs(diff-12*Math.round(diff/12))
   if(distance<2){
    hits.add(s)
    if(!seen.has(s)){
     points+=Math.round(10*(1-distance/2))
     seen.add(s)
     $('score').textContent=points+' pkt'
    }
   }
  }
  g.fillStyle=seen.has(s)?'#ff79ba':'#ffda24'
  g.fillRect(x+(s-t)*width/5,y(n),width/100+1,5)
 }
 if(stream&&!audio.paused)judge(time)
 drawSparks(performance.now())
 if(live!==null){
  g.fillStyle='#ff79ba'
  g.beginPath()
  g.ellipse(x,y(live),7*canvas.height/180,7,0,0,Math.PI*2)
  g.fill()
 }
}
load()
draw()
