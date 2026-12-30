;(()=>{
 const dialog=$('roulette'),disc=$('wheelDisc'),list=$('wheelList')
 const all=$('wheelAll'),filter=$('wheelSearch'),singer=$('wheelName')
 const tau=Math.PI*2
 const take=list=>list[Math.floor(Math.random()*list.length)]
 const motion=matchMedia('(prefers-reduced-motion: reduce)')
 // Unseen IDs are included automatically when more tracks arrive.
 const excluded=new Set(),played=new Set()
 let rows=[],slots=[],track,angle=0,frame,party,muted=false
 const bulbs=dialog.querySelector('.bulbs')
 for(let i=0;i<48;i++){
  const lamp=document.createElement('i')
  lamp.style.transform='rotate('+(i*7.5)+'deg) translateY(-46.6cqw)'
  bulbs.append(lamp)
 }

 function paint(){
  const c=disc.getContext('2d'), count=slots.length,step=tau/(count||1)
  c.save()
  c.translate(640,640)
  c.clearRect(-640,-640,1280,1280)
  c.rotate(-Math.PI/2)
  const colors=[['#6d0f24','#fe3144'],['#1b0736','#522170'],['#860932','#ff2769'],['#160c37','#43216a']]
  if(!count){
   c.fillStyle='#280d2a'
   c.fillRect(-640,-640,1280,1280)
  }
  for(let i=0;i<count;i++){
   c.save()
   c.rotate(i*step)
   const [dark,light]=colors[i%4]
   const gradient=c.createRadialGradient(0,0,110,0,0,645)
   gradient.addColorStop(0,dark)
   gradient.addColorStop(.66,light)
   gradient.addColorStop(1,dark)
   c.fillStyle=gradient
   c.beginPath()
   c.moveTo(0,0)
   c.arc(0,0,642,-step/2,step/2)
   c.closePath()
   c.fill()
   c.lineWidth=Math.min(4,240/count)
   c.strokeStyle='#ffcb6b'
   c.stroke()
   c.strokeStyle='#ffcf8077'
   c.lineWidth=2
   c.beginPath()
   c.arc(0,0,554,-step/2,step/2)
   c.stroke()
   c.textAlign='center'
   c.textBaseline='middle'
   const {title,number}=slots[i]
   // One equal sector per selected track. Numbers match the list on dense wheels.
   const size=Math.min(72,Math.floor(step*205))
   if(count<=32){
    c.fillStyle='#ffdd83'
    c.font='900 37px DM'
    c.fillText('★',595,0)
   }
   c.fillStyle='#fff7d9'
   c.shadowColor='#21051e'
   c.shadowBlur=6
   c.shadowOffsetY=4
   if(count<=32){
    let label=title.toLocaleUpperCase('pl')
    let font=size
    c.font=font+'px Anton'
    while(c.measureText(label).width>324 && font>36)c.font=(font-=2)+'px Anton'
    const chars=Array.from(label).slice(0,24)
    while(c.measureText(label).width>327 && chars.length){
     chars.pop()
     label=chars.join('')+'…'
    }
    c.fillText(label,366,3)
   }else if(count<=200){
    c.font=Math.floor(step*420)+'px Anton'
    c.fillText(String(number),475,1)
   }
   c.restore()
  }
  c.restore()
 }

 function updateSelection(){
  slots=rows.filter(row=>row.box.checked)
  $('wheelSpin').disabled=!slots.length
  $('wheelPool').textContent=slots.length?'Na kole '+slots.length+' / '+rows.length:'Zaznacz utwór'
  updateMaster()
  paint()
 }
 function updateMaster(){
  const visible=rows.filter(row=>!row.label.hidden)
  const checked=visible.filter(row=>row.box.checked).length
  all.disabled=!visible.length
  all.checked=!!visible.length&&checked===visible.length
  all.indeterminate=checked>0&&checked<visible.length
  $('wheelAllLabel').textContent=filter.value.trim()?'Wyniki':'Wszystkie'
  $('wheelEmpty').hidden=!!visible.length
 }
 function setChecked(row,checked){
  row.box.checked=checked
  if(checked)excluded.delete(row.item.id)
  else excluded.add(row.item.id)
 }
 all.onchange=()=>{
  for(const row of rows)if(!row.label.hidden)setChecked(row,all.checked)
  updateSelection()
 }
 filter.oninput=()=>{
  const terms=normalizeTitle(filter.value.trim()).split(/\s+/)
  for(const row of rows)row.label.hidden=!terms.every(term=>row.key.includes(term))
  list.scrollTop=0
  updateMaster()
 }
 function renderList(){
  filter.value=''
  const fragment=document.createDocumentFragment()
  rows=tracks.map((item,i)=>{
   const {title,artist}=trackParts(item)
   const label=document.createElement('label')
   const box=document.createElement('input')
   box.type='checkbox'
   box.checked=!excluded.has(item.id)
   const number=i+1
   const ordinal=document.createElement('span')
   ordinal.textContent=String(number).padStart(2,'0')
   ordinal.setAttribute('aria-hidden','true')
   const info=document.createElement('span')
   const name=document.createElement('strong')
   name.textContent=title
   info.append(name)
   if(artist){
    const by=document.createElement('small')
    by.textContent=artist
    info.append(by)
   }
   const time=document.createElement('time')
   time.textContent=clock(item.duration)
   label.title=item.title
   label.append(box,ordinal,info,time)
   fragment.append(label)
   const row={item,label,box,number,title,key:normalizeTitle(item.title)}
   box.onchange=()=>{setChecked(row,box.checked);updateSelection()}
   return row
  })
  const empty=document.createElement('p')
  empty.id='wheelEmpty'
  empty.textContent='Brak pasujących utworów'
  fragment.append(empty)
  list.replaceChildren(fragment)
  list.scrollTop=0
  updateSelection()
 }

 function setup(){
  cancelAnimationFrame(frame)
  party?.clear()
  dialog.classList.remove('won','spinning')
  $('wheelTitle').textContent='RULETKA'
  $('wheelForm').hidden=false
  $('wheelShow').hidden=true
  $('wheelOutcome').hidden=true
  $('wheelStatus').textContent=''
  renderList()
  dialog.scrollTop=0
  $('wheelSpin').focus({preventScroll:true})
 }
 $('openWheel').onclick=()=>{
  if(playing||!tracks.length)return
  stop()
  singer.value=$('name').value
  dialog.showModal()
  setup()
  document.fonts.ready.then(()=>{if(dialog.open&&!$('wheelForm').hidden)paint()})
 }
 $('wheelEdit').onclick=setup
 $('wheelSound').onclick=()=>{
  muted=!muted
  $('wheelSound').setAttribute('aria-pressed',String(!muted))
  $('wheelSound').firstElementChild.className=muted?'icon-volume-x':'icon-volume-2'
  if(muted)quiet()
 }
 dialog.addEventListener('close',()=>{
  cancelAnimationFrame(frame)
  party?.clear()
  quiet()
 })
 function displayTrack(item,final){
  const {artist,title}=trackParts(item)
  $('wheelTrack').textContent=title
  $('wheelArtist').textContent=artist
  const art=$('wheelArt')
  art.classList.toggle('hasArt',!!(final&&item.cover))
  art.style.backgroundImage=final&&item.cover?coverURL(item):'none'
 }
 function openTrack(){
  dialog.close()
  choose(track)
  $('name').value=singer.value.trim()
  $('deck').scrollIntoView({block:'nearest'})
 }
 function enterStage(tv){
  if(!singer.value.trim()){
   singer.value=''
   singer.reportValidity()
   return
  }
  openTrack()
  $(tv?'tv':'sing').click()
 }
 $('wheelPick').onclick=openTrack
 $('wheelSing').onclick=()=>enterStage(false)
 $('wheelTV').onclick=()=>enterStage(true)
 singer.onkeydown=e=>{if(e.key==='Enter')enterStage(false)}
 $('wheelForm').onsubmit=e=>{e.preventDefault();spin()}
 $('wheelRedo').onclick=spin

 function spin(){
  if(!slots.length||dialog.classList.contains('spinning'))return
  cancelAnimationFrame(frame)
  party?.clear()
  dialog.classList.remove('won')
  dialog.classList.add('spinning')
  $('wheelForm').hidden=$('wheelOutcome').hidden=true
  $('wheelShow').hidden=false
  $('wheelTitle').textContent='CO GRAMY?'
  $('wheelStatus').textContent='Trwa losowanie'
  dialog.scrollTop=0
  const fresh=slots.filter(row=>!played.has(row.item.id))
  const selected=take(fresh.length?fresh:slots)
  track=selected.item
  const index=slots.indexOf(selected)
  const step=tau/slots.length, start=angle%tau
  const delta=6*tau+((tau-index*step-start+tau)%tau)
  const begin=performance.now(), duration=motion.matches?0:5500
  let lastIndex=-1
  if(!muted)audio.context?.resume().catch(()=>{})
  effect('launch')
  function turn(now){
   if(!dialog.open)return
   const elapsed=Math.max(0,now-begin)
   const t=duration?Math.min(elapsed/duration,1):1
   // Accelerate for the first 12%, then coast to the exact centre of the winner.
   const ramp=.12, speed=1/(ramp/2+(1-ramp)/3)
   const progress=t<ramp?speed*t*t/(2*ramp):1-speed*(1-ramp)/3*((1-t)/(1-ramp))**3
   angle=start+delta*progress
   disc.style.transform='rotate('+angle+'rad)'
   const at=(slots.length-Math.round(angle/step)%slots.length)%slots.length
   if(lastIndex!==at){
    lastIndex=at
    displayTrack(slots[at].item,false)
    if(t<1){
     effect('tick')
     if(t>.55)dialog.querySelector('.wheelPin').animate([{transform:'rotate(-19deg)'},{transform:'rotate(0)'}],{duration:100})
    }
   }
   if(t<1){frame=requestAnimationFrame(turn);return}
   if(!fresh.length)played.clear()
   played.add(track.id)
   dialog.classList.replace('spinning','won')
   $('wheelTitle').textContent='BINGO!'
   displayTrack(track,true)
   $('wheelOutcome').hidden=false
   $('wheelStatus').textContent='Wylosowano '+track.title
   $('wheelPick').focus({preventScroll:true})
   effect('boom')
   if(!motion.matches){
    party=fireworks()
    dialog.querySelector('.wheelStand').animate([{transform:'scale(.96)'},{transform:'scale(1.05)'},{transform:'scale(1)'}],{duration:480})
   }
  }
  frame=requestAnimationFrame(turn)
 }

 // Short mechanical clicks, a rush of air and a low impact, on the player's clock.
 let noise,bus
 function quiet(){
  bus?.disconnect()
  bus=null
 }
 function effect(kind){
  const ctx=audio.context
  if(muted||!ctx||!audio.volumeLevel)return
  if(!bus){
   bus=ctx.createGain()
   bus.connect(ctx.destination)
  }
  bus.gain.value=audio.volumeLevel
  if(!noise){
   noise=ctx.createBuffer(1,ctx.sampleRate,ctx.sampleRate)
   const data=noise.getChannelData(0)
   for(let i=0;i<data.length;i++)data[i]=Math.random()*2-1
  }
  const now=ctx.currentTime, tick=kind==='tick', launch=kind==='launch'
  const length=tick ? .032 : launch ? .7 : .95
  const src=ctx.createBufferSource(), filter=ctx.createBiquadFilter(), env=ctx.createGain()
  src.buffer=noise
  filter.type=tick?'bandpass':'lowpass'
  filter.frequency.setValueAtTime(tick?3200:launch?120:2700,now)
  filter.frequency.exponentialRampToValueAtTime(tick?1100:launch?2200:70,now+length)
  env.gain.setValueAtTime(.001,now)
  env.gain.exponentialRampToValueAtTime(tick ? .24 : launch ? .13 : .32,now+(launch ? .53 : .003))
  env.gain.exponentialRampToValueAtTime(.0001,now+length)
  src.connect(filter).connect(env).connect(bus)
  src.start(now)
  src.stop(now+length)
  if(kind==='boom'){
   const hit=ctx.createOscillator(), gain=ctx.createGain()
   hit.frequency.setValueAtTime(140,now)
   hit.frequency.exponentialRampToValueAtTime(35,now+.36)
   gain.gain.setValueAtTime(.18,now)
   gain.gain.exponentialRampToValueAtTime(.0001,now+.68)
   hit.connect(gain).connect(bus)
   hit.start(now)
   hit.stop(now+.69)
  }
 }

 function fireworks(){
  const canvas=$('wheelFire'), c=canvas.getContext('2d')
  const w=canvas.width=innerWidth,h=canvas.height=innerHeight
  const size=Math.min(w,h)
  const palette=['#ffda45','#fff7a4','#ff3484','#80eeff','#ff8622']
  const begin=performance.now(), particles=[]
  const flares=[[0,.22,.46],[130,.78,.26],[350,.48,.48],[650,.1,.19],[860,.9,.42],[1180,.33,.2],[1550,.74,.15]]
  function burst(x,y){
   const color=take(palette)
   for(let i=0;i<76;i++){
    const theta=i*tau/76,speed=(.17+Math.random()*.55)*size
    particles.push({x,y,vx:Math.cos(theta)*speed,vy:Math.sin(theta)*speed,life:.6+Math.random()*.7,color:i%3?color:'#fff5c3'})
   }
  }
  for(let i=0;i<180;i++){
   const side=i%2?1:-1
   particles.push({x:side===1?0:w,y:h,vx:side*w*(.06+Math.random()*.52),vy:-h*(.7+Math.random()*.9),
    life:1.9+Math.random()*2,color:take(palette),paper:true,tilt:i})
  }
  let prev=begin,nextJet=0
  function clear(){
   cancelAnimationFrame(frame)
   c.clearRect(0,0,w,h)
  }
  function draw(now){
   const elapsed=now-begin,dt=Math.max(0,Math.min(.05,(now-prev)/1000))
   prev=now
   if(elapsed>4300||!dialog.open){clear();return}
   c.clearRect(0,0,w,h)
   while(flares.length&&elapsed>=flares[0][0]){
    const [time,x,y]=flares.shift()
    burst(w*x,h*y)
    if(time===650||time===1550)effect('pop')
   }
   // Twin gold spark fountains at the edges of the screen.
   if(elapsed<1750&&elapsed>=nextJet){
    nextJet=elapsed+23
    for(const dir of [-1,1]){
     for(let i=0;i<3;i++){
      particles.push({x:dir>0?0:w,y:h,vx:dir*size*(.04+Math.random()*.54),
       vy:-h*(.5+Math.random()*1.25),life:.28+Math.random()*.6,color:i?'#ffbd39':'#fff4ae'})
     }
    }
   }
   for(const p of particles){
    p.life-=dt
    if(p.life<=0)continue
    const x=p.x,y=p.y,drag=Math.exp(-dt*(p.paper ? .45 : 1.65))
    p.vx*=drag
    p.vy=p.vy*drag+dt*h*(p.paper ? .94 : .38)
    p.x+=dt*p.vx
    p.y+=dt*p.vy
    c.globalAlpha=Math.min(1,p.life*2)
    if(p.paper){
     c.save()
     c.translate(x,y)
     c.rotate(p.tilt+elapsed*.006)
     c.fillStyle=p.color
     c.fillRect(-5,-3,11,6*Math.cos(elapsed*.008+p.tilt))
     c.restore()
    }else{
     c.strokeStyle=p.color
     c.lineWidth=2
     c.beginPath()
     c.moveTo(x-p.vx*.028,y-p.vy*.028)
     c.lineTo(p.x,p.y)
     c.stroke()
     c.fillStyle='#fffee6'
     c.fillRect(p.x-1.5,p.y-1.5,3,3)
    }
   }
   frame=requestAnimationFrame(draw)
  }
  frame=requestAnimationFrame(draw)
  return {clear}
 }
})()

