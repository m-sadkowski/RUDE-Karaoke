from pathlib import Path
import numpy as np
import subprocess, time, sys, os, threading
sys.path.insert(0,str(Path(__file__).resolve().parent/'gpu'))
import onnxruntime as rt
from scipy import fft
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parent
MODELS = ROOT/'models'

# A queue runs in one dedicated thread. Its models die with that thread.
_models = threading.local()

def separator():
    if hasattr(_models,'separator'):
        return _models.separator
    options = rt.SessionOptions()
    options.intra_op_num_threads = min(6,os.cpu_count() or 4)
    providers = ['CPUExecutionProvider']
    if 'CUDAExecutionProvider' in rt.get_available_providers():
        rt.preload_dlls(directory='')
        providers.insert(0,('CUDAExecutionProvider',{'cudnn_conv_algo_search':'HEURISTIC',
                                                    'arena_extend_strategy':'kSameAsRequested'}))
    model = rt.InferenceSession(str(MODELS/'vocal.onnx'),options,providers=providers)
    print(model.get_providers(),flush=True)
    _models.separator = model
    return model

def separate(source, folder, progress):
    raw = subprocess.check_output(['ffmpeg','-v','error','-i',str(source),'-vn','-ar','44100','-ac','2','-f','f32le','-'])
    mix = np.frombuffer(raw,np.float32).reshape(-1,2).T
    if not mix.size or not np.isfinite(mix).all():
        raise ValueError('Nieprawidłowy plik audio')
    model = separator()
    # Return temporary CUDA allocations before Whisper and the image renderer run.
    trim = rt.RunOptions()
    if 'CUDAExecutionProvider' in model.get_providers():
        trim.add_run_config_entry('memory.enable_memory_arena_shrinkage','gpu:0')
    size, hop = 7680,1024
    length = hop*255+size
    step = hop*224
    window = np.hanning(size).astype('f')
    padded = np.pad(mix,((0,0),(size//2,length)))
    voice = np.zeros_like(padded)
    weights = np.zeros(padded.shape[1],np.float32)
    for pos in range(0,mix.shape[1],step):
        progress('Oddzielanie wokalu',int(70*pos/mix.shape[1]))
        block = padded[:,pos:pos+length]
        frames = np.lib.stride_tricks.sliding_window_view(block,size,axis=1)[:,::hop]
        spec = fft.rfft(frames*window).transpose(0,2,1)[:,:3072]
        data = np.stack([spec.real,spec.imag],axis=1).reshape(1,4,3072,256)
        options = trim if pos+step>=mix.shape[1] else None
        result = model.run(None,{'input':data},options)[0].reshape(2,2,3072,256)
        restored = fft.irfft((result[:,0]+1j*result[:,1]).transpose(0,2,1),n=size)
        for i in range(256):
            section = slice(pos+i*hop,pos+i*hop+size)
            voice[:,section] += restored[:,i]*window
            weights[section] += window**2
    region = slice(size//2,size//2+mix.shape[1])
    vocal = voice[:,region]/weights[region]
    wavfile.write(folder/'voice.wav',44100,vocal.mean(axis=0))
    backing = mix-vocal
    wavfile.write(folder/'back.wav',44100,(backing.T/max(1,np.abs(backing).max())*32767).astype('i2'))

def transcribe(folder,progress,text='',retry=False):
    words,_ = transcribe_with_language(folder,progress,text,retry)
    return words

def transcribe_with_language(folder,progress,text='',retry=False):
    if 'CUDAExecutionProvider' in rt.get_available_providers():
        try:
            rt.preload_dlls(directory='')
            return recognize(folder,progress,text,retry,'cuda')
        except (RuntimeError,OSError) as exc:
            _models.__dict__.pop('cuda',None)
            print('Whisper CPU fallback:',exc,flush=True)
    return recognize(folder,progress,text,retry,'cpu')

def whisper_model(device):
    cached = getattr(_models,device,None)
    if cached is not None:
        if device=='cuda' and not cached.model.model_is_loaded:
            cached.model.load_model()
        return cached
    from faster_whisper import WhisperModel
    precision = 'float16' if device=='cuda' else 'int8'
    model = WhisperModel(str(MODELS/'whisper'),device=device,compute_type=precision,cpu_threads=min(6,os.cpu_count() or 4))
    setattr(_models,device,model)
    return model

def park_whisper():
    cached = getattr(_models,'cuda',None)
    if cached is not None:
        try:
            cached.model.unload_model(to_cpu=True)
        except (RuntimeError,OSError):
            del _models.cuda

def recognize(folder,progress,text,retry,device):
    model = whisper_model(device)
    segments,info = model.transcribe(str(folder/'voice.wav'),word_timestamps=True,beam_size=3 if retry else 2,
        chunk_length=16 if retry else 30,condition_on_previous_text=False,
        initial_prompt=text[:180] if retry else None,temperature=0 if retry else (0,.2,.4),
        max_new_tokens=160 if retry else 280)
    words = []
    for segment in segments:
        if retry:
            progress('Ponowna analiza krótszych fragmentów',95+int(3*segment.end/info.duration))
        else:
            progress('Rozpoznawanie słów',70+int(22*segment.end/info.duration))
        words.extend((w.word.strip(),w.start,w.end) for w in segment.words)
    if not retry and words and words[0][1]>9:
        rate, voice = wavfile.read(folder/'voice.wav')
        energy = np.abs(voice[:int(words[0][1]*rate)])
        starts = np.flatnonzero(energy>max(.01,energy.max()*.12))
        if len(starts) and starts[0]/rate < words[0][1]-4:
            begin = max(0,starts[0]/rate-.5)
            progress('Dopasowanie początku',92)
            first,_ = model.transcribe(str(folder/'voice.wav'),language=info.language,word_timestamps=True,
                clip_timestamps=f'{begin},{words[0][1]+1}',initial_prompt=text[:230],beam_size=2)
            extra = [(w.word.strip(),w.start,w.end) for s in first for w in s.words if w.end<=words[0][1]]
            words = extra+words
    return words,info.language

if __name__=='__main__':
    import json
    folder = Path(sys.argv[2])
    folder.mkdir(exist_ok=True)
    start = time.monotonic()
    def report(stage,n):
        print(stage,n,round(time.monotonic()-start,1),flush=True)
    separate(sys.argv[1],folder,report)
    report('Whisper',70)
    (folder/'words.json').write_text(json.dumps(transcribe(folder,report)),encoding='utf8')
    report('OK',100)
