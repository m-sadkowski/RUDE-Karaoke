// Both stems share one audio clock, including after a jump or pause.
class KaraokeMix {
 constructor(){
  this.offset=0
  this.paused=true
  this.ended=false
  this.sources=[]
  this.gains=[]
  this.level=0
  this.volumeLevel=1
  this.generation=0
 }
 get currentTime(){
  if(this.paused)return this.offset
  return Math.min(this.duration,this.offset+Math.max(0,this.context.currentTime-this.started))
 }
 set currentTime(t){
  const running=!this.paused
  if(running)this.pause()
  this.offset=Math.min(this.duration||0,Math.max(0,t))
  this.ended=false
  if(running)this.start()
 }
 set volume(level){
  this.volumeLevel=level
  if(this.master)this.master.gain.setTargetAtTime(level,this.context.currentTime,.01)
 }
 set vocal(level){
  this.level=level
  // Linear interpolation preserves the backing shared by the two recordings.
  this.gains.forEach((g,i)=>g.gain.setTargetAtTime(i?level:1-level,this.context.currentTime,.013))
 }
 load(track,onWave){
  this.pause()
  this.offset=0
  this.ended=false
  this.duration=track.duration
  this.request?.abort()
  const controller=this.request=new AbortController()
  this.context??=new AudioContext({sampleRate:44100})
  const decode=async mode=>{
   const response=await fetch('/audio/'+track.id+'/'+mode,{signal:controller.signal})
   if(!response.ok)throw Error('Nie można otworzyć nagrania.')
   const data=await response.arrayBuffer()
   controller.signal.throwIfAborted()
   const buffer=await this.context.decodeAudioData(data)
   controller.signal.throwIfAborted()
   if(mode==='karaoke')onWave(buffer)
   return buffer
  }
  this.buffers=null
  this.ready=Promise.all(['karaoke','original'].map(decode)).then(buffers=>{
   if(!controller.signal.aborted)this.buffers=buffers
  }).catch(error=>error)
 }
 async play(){
  const generation=this.generation
  const [,error]=await Promise.all([this.context.resume(),this.ready])
  if(generation!==this.generation)return false
  if(error)throw error
  if(this.offset>=this.duration)this.offset=0
  this.start()
  return true
 }
 start(){
  const ctx=this.context
  if(!this.master){
   this.master=ctx.createGain()
   this.master.gain.value=this.volumeLevel
   this.master.connect(ctx.destination)
   this.spectrum=ctx.createAnalyser()
   this.spectrum.fftSize=1024
   this.spectrum.smoothingTimeConstant=.72
   this.spectrum.connect(this.master)
   this.gains=this.buffers.map((_,i)=>{
    const node=ctx.createGain()
    node.gain.value=i?this.level:1-this.level
    node.connect(this.spectrum)
    return node
   })
  }
  this.started=ctx.currentTime+.015
  this.paused=false
  this.sources=this.buffers.map((buffer,i)=>{
   const node=ctx.createBufferSource()
   node.buffer=buffer
   node.connect(this.gains[i])
   node.start(this.started,Math.min(buffer.duration,this.offset))
   return node
  })
  this.sources[0].onended=()=>{
   this.pause()
   this.offset=this.duration
   this.ended=true
   this.onended?.()
  }
 }
 pause(){
  this.generation++
  this.offset=this.currentTime
  this.paused=true
  for(const node of this.sources){
   node.onended=null
   node.stop()
   node.disconnect()
  }
  this.sources=[]
 }
}

// Paint at reduced resolution and 30 fps. The analyser taps the mix, never the mic.
class StageLights {
 constructor(canvas){
  this.canvas=canvas
  this.ctx=canvas.getContext('2d')
  this.bins=new Uint8Array(512)
  this.last=0
  this.energy=0
 }
 paint(audio,palette){
  const now=performance.now()
  if(!audio.spectrum||audio.paused||now-this.last<33)return
  this.last=now
  const canvas=this.canvas,ctx=this.ctx
  const w=Math.min(1050,canvas.clientWidth),h=Math.round(w*canvas.clientHeight/canvas.clientWidth)
  if(!w||!h)return
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
  audio.spectrum.getByteFrequencyData(this.bins)
  const low=(this.bins[1]+this.bins[2]+this.bins[3]+this.bins[4])/1020
  this.energy+=.18*(low-this.energy)
  const pulse=Math.max(0,low-this.energy)
  const t=audio.currentTime
  ctx.clearRect(0,0,w,h)
  ctx.globalCompositeOperation='lighter'
  for(let side=0;side<2;side++){
   const x=side?w:0,y=h*(.52+.22*Math.sin(t*.53+side*3))
   const r=w*(.24+.18*this.energy+.22*pulse)
   const glow=ctx.createRadialGradient(x,y,0,x,y,r)
   glow.addColorStop(0,palette[side])
   glow.addColorStop(1,palette[side]+'00')
   ctx.fillStyle=glow
   ctx.globalAlpha=.12+.19*this.energy+.18*pulse
   ctx.fillRect(0,0,w,h)
   ctx.strokeStyle=palette[side]
   ctx.lineWidth=Math.max(.8,w/850)
   for(let j=0;j<52;j++){
    const band=this.bins[2+Math.floor(j*j*.066)]/255
    const a=1.38*(j/51-.5)+.1*Math.sin(.53*t)
    const length=(.018+.13*band*band+.045*pulse)*w
    ctx.globalAlpha=.13+.33*band
    ctx.beginPath()
    ctx.moveTo(x,y+Math.sin(a)*h*.64)
    ctx.lineTo(x+(side?-1:1)*length,y+Math.sin(a)*(h*.64+length))
    ctx.stroke()
   }
  }
  ctx.globalAlpha=1
 }
}
