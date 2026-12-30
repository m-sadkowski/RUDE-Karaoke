// Read only MP3 title/artist frames locally. No media bytes leave the browser.
async function mp3Tags(file){
 if(!file||!(/\.mp3$/i.test(file.name)||file.type==='audio/mpeg'))return {}
 const bytes=new Uint8Array(await file.slice(0,512*1024).arrayBuffer())
 const ascii=new TextDecoder('latin1')
 const code=(i,len)=>ascii.decode(bytes.subarray(i,i+len))
 const tags={}
 if(code(0,3)==='ID3'&&[3,4].includes(bytes[3])){
  const number=(i,bits)=>bytes.subarray(i,i+4).reduce((a,v)=>a*2**bits+v,0)
  const end=Math.min(bytes.length,number(6,7)+10)
  let i=10
  if(bytes[5]&64)i+=bytes[3]===4?number(i,7):4+number(i,8)
  while(i+10<=end){
   const id=code(i,4),size=number(i+4,bytes[3]===4?7:8)
   i+=10
   if(size<1||i+size>end)break
   const encoding=['latin1','utf-16le','utf-16be','utf-8'][bytes[i]]
   if(encoding&&(id==='TPE1'||id==='TIT2')){
    const codec=bytes[i]===1&&bytes[i+1]===254?'utf-16be':encoding
    tags[id==='TPE1'?'artist':'title']=new TextDecoder(codec).decode(bytes.subarray(i+1,i+size)).split('\0')[0].trim()
   }
   i+=size
  }
 }
 if(!tags.artist||!tags.title){
  const tail=ascii.decode(await file.slice(-128).arrayBuffer())
  if(tail.startsWith('TAG')){
   tags.title||=tail.slice(3,33).replaceAll('\0','').trim()
   tags.artist||=tail.slice(33,63).replaceAll('\0','').trim()
  }
 }
 return tags
}

function lookupNames(label,channel='',tags={}){
 const raw=label.replace(/\.(?:mp3|wav|flac|m4a|ogg|aac|webm|mp4|opus|wma)$/i,'')
  .replace(/^\s*\d{1,2}[.)_-]\s+/,'').replace(/_/g,' ').trim()
 const parts=raw.match(/^(.+?)\s+[-–—|]\s+(.+)$/)
 const artist=tags.artist||parts?.[1]||channel||''
 const title=tags.title||parts?.[2]||raw
 const junk=/\s*[\[(](?:[^\])]*\b(?:official|video|teledysk|lyrics?|tekst|visuali[sz]er|audio|klip|HD|4K)\b[^\])]*|prod\.?[^\])]*|(?:feat|ft)\.?\s+[^\])]+)[\])]/gi
 const clean=s=>s.replace(junk,'').replace(/\s+(?:feat\.?|ft\.?|prod\.?)\s+.+$/i,'').trim().slice(0,250)
 return {
  artist:clean(artist.replace(/\s*[-–]\s*Topic$|VEVO$/i,'')),
  title:/^https?:\/\//.test(title)?'':clean(title.replace(/\s*[-|]?\s+(?:official\s+)?(?:music video|video|lyrics|teledysk|official audio|visualizer)$/i,''))
 }
}

function localDuration(file){
 return new Promise(resolve=>{
  const media=new Audio()
  const url=URL.createObjectURL(file)
  const done=()=>{
   const length=media.duration
   clearTimeout(timer)
   media.onloadedmetadata=media.onerror=null
   media.removeAttribute('src')
   media.load()
   URL.revokeObjectURL(url)
   resolve(length>0&&length<86400?Math.round(length):null)
  }
  const timer=setTimeout(done,1500)
  media.preload='metadata'
  media.onloadedmetadata=media.onerror=done
  media.src=url
 })
}

const lyricSearch=(()=>{
 const el=id=>document.getElementById(id)
 const toggle=el('autoLyrics'),dialog=el('lyricDialog'),choices=el('lyricChoices')
 const artist=el('lyricArtist'),title=el('lyricTitle'),status=el('lyricState'),select=el('lyricChoice')
 const tasks=[]
 let selected=null,busy=false,running=null
 toggle.checked=localStorage.getItem('rude.autoLyrics')!=='off'
 function display(item,message){
  item.find.querySelector('span').textContent=message
  if(selected===item&&dialog.open)show(item)
 }
 function count(){
  const n=tasks.length+Number(!!running)
  el('lookupCount').textContent=n?'Pozostało do sprawdzenia · '+n:''
 }
 function cancel(item){
  for(let i=tasks.length-1;i>=0;i--)if(tasks[i].item===item)tasks.splice(i,1)
  if(running?.item===item)running.controller.abort()
  item.lookupKey={}
  count()
 }
 function manualEdit(item){
  if(item.filling)return
  cancel(item)
  item.found=[]
  item.lookupStatus=''
  display(item,'Szukaj tekstu')
 }
 function apply(item,choice){
  if(item.queued||item.input.disabled||!item.card.isConnected)return
  item.filling=true
  item.input.value=choice.lyrics
  item.input.dispatchEvent(new Event('input',{bubbles:true}))
  item.filling=false
  preview(item)
  item.lookupStatus='Dopasowano w LRCLIB · '+choice.artist+' – '+choice.title
  display(item,'LRCLIB · Sprawdź lub zmień tekst')
 }
 function links(){
  const q=(artist.value+' '+title.value).trim()
  el('tekstowo').href='https://www.tekstowo.pl/szukaj?search-query='+encodeURIComponent(q)
  el('lyricFind').href='https://www.google.com/search?q='+encodeURIComponent('site:lyrics.lyricfind.com '+q)
 }
 function sample(){
  const choice=selected?.found[select.selectedIndex]
  el('lyricSample').textContent=choice?.lyrics||''
 }
 function show(item){
  const loading=tasks.some(t=>t.item===item)||running?.item===item&&!running.controller.signal.aborted
  el('lyricSearch').disabled=loading
  status.textContent=loading?'Szukam w LRCLIB…':item.lookupStatus||'Popraw wykonawcę i tytuł, jeśli potrzeba.'
  choices.hidden=loading||!item.found.length
  if(!choices.hidden){
   select.replaceChildren(...item.found.map((r,i)=>new Option((i+1)+'. '+r.artist+' – '+r.title+(r.seconds?' · '+clock(r.seconds):''),String(i))))
   el('acceptLyrics').textContent=item.input.value.trim()?'Zastąp obecny tekst':'Wstaw tekst'
   sample()
  }
 }
 function open(item){
  selected=item
  const index=tasks.findIndex(t=>t.item===item)
  if(index>0)tasks.unshift(tasks.splice(index,1)[0])
  artist.value=item.query.artist
  title.value=item.query.title
  links()
  show(item)
  dialog.showModal()
  if(!artist.value)artist.focus()
 }
 dialog.addEventListener('close',()=>{selected=null})
 artist.oninput=title.oninput=()=>{links();choices.hidden=true}
 select.onchange=sample
 el('acceptLyrics').onclick=()=>{
  const choice=selected?.found[select.selectedIndex]
  if(choice){apply(selected,choice);dialog.close()}
 }
 el('lookupForm').onsubmit=e=>{
  e.preventDefault()
  if(!selected||!title.value.trim())return
  selected.query={artist:artist.value.trim(),title:title.value.trim()}
  enqueue(selected,true)
 }
 function enqueue(item,manual=false){
  if(!item.card.isConnected||item.queued||item.input.disabled)return
  if(!manual&&(!toggle.checked||item.input.value.trim()||!item.query.artist||!item.query.title))return
  cancel(item)
  item.found=[]
  const task={item,manual,key:item.lookupKey,controller:new AbortController()}
  if(manual)tasks.unshift(task)
  else tasks.push(task)
  display(item,'Szukanie tekstu…')
  count()
  pump()
 }
 async function pump(){
  if(busy)return
  busy=true
  try{
   while(tasks.length){
    const task=running=tasks.shift()
    const {item,manual,key,controller}=task
    count()
    try{
     if(item.file&&!item.duration)item.duration=await localDuration(item.file)
     if(item.lookupKey!==key)continue
     const response=await fetch('/lyrics',{method:'POST',
      headers:{'Content-Type':'application/json','X-Karaoke':'1'},
      body:JSON.stringify({...item.query,duration:item.duration||null}),signal:controller.signal})
     const data=await response.json()
     if(item.lookupKey!==key||!item.card.isConnected||item.queued||item.input.disabled)continue
     if(!response.ok)throw Error(data.error||'Błąd wyszukiwania.')
     item.found=data.choices
     if(data.auto&&!manual&&!item.input.value.trim()&&document.activeElement!==item.input&&selected!==item){
      apply(item,data.choices[0])
     }else{
      item.lookupStatus=data.choices.length?'Sprawdź wersję i wybierz tekst.':'Brak dopasowania. Zmień zapytanie lub wklej tekst ręcznie.'
      display(item,data.choices.length?'Wybierz tekst ('+data.choices.length+')':'Brak wyniku · Zmień zapytanie')
     }
    }catch(error){
     if(item.lookupKey===key){
      item.lookupStatus=error.message
      display(item,'Nie udało się wyszukać · Spróbuj ponownie')
     }
    }finally{
     running=null
     count()
     if(selected===item&&dialog.open)show(item)
    }
   }
  }finally{busy=false}
 }
 toggle.onchange=()=>{
  localStorage.setItem('rude.autoLyrics',toggle.checked?'on':'off')
  for(const item of items){
   if(item.queued||item.input.value.trim())continue
   if(toggle.checked)enqueue(item)
   else if(!item.found.length){cancel(item);display(item,'Szukaj tekstu')}
  }
 }
 async function add(item,label,channel,duration){
  item.find=item.card.querySelector('.findLyrics')
  item.find.onclick=()=>open(item)
  item.duration=duration
  item.query=lookupNames(label,channel)
  item.found=[]
  const key=item.lookupKey={}
  if(item.file){
   const tags=await mp3Tags(item.file).catch(()=>({}))
   if(item.lookupKey!==key||selected===item||!item.card.isConnected)return
   item.query=lookupNames(label,channel,tags)
  }
  enqueue(item)
 }
 return {add,edited:manualEdit,remove:cancel}
})()
