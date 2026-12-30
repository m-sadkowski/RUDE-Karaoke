import json
import threading
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

_models = threading.local()

def verifier(language):
    if language in _models.__dict__:
        return _models.__dict__[language]
    import onnxruntime as rt
    models = Path(__file__).parent/'models'
    vocab = json.loads((models/f'{language}.json').read_text('utf8'))
    symbols = {index:char for char,index in vocab.items()}
    options = rt.SessionOptions()
    options.intra_op_num_threads = 4
    model = rt.InferenceSession(str(models/f'{language}.onnx'),options,providers=['CPUExecutionProvider'])
    _models.__dict__[language] = model,symbols
    return model,symbols

def verification_words(folder,language):
    model,symbols = verifier(language)
    rate, voice = wavfile.read(folder/'voice.wav')
    samples = resample_poly(voice,16000,rate)
    words = []
    word = ''
    previous = None
    for pos in range(0,len(samples),160000):
        left = max(0,pos-32000)
        chunk = samples[left:pos+192000]
        if len(chunk)<400:
            break
        chunk = (chunk-chunk.mean())/max(.002,chunk.std())
        logits = model.run(None,{'input_values':chunk[None,:]})[0][0]
        for frame,token in enumerate(logits.argmax(axis=1)):
            sample = left+frame*320
            if not pos<=sample<pos+160000:
                continue
            t = sample/16000
            if token!=previous and token>=4:
                char = symbols[token]
                if word and (char=='|' or t-end>.7):
                    words.append((word,start,end))
                    word=''
                if char!='|':
                    if not word:
                        start=t
                    word+=char
                    end=t+.04
            previous=token
    if word:
        words.append((word,start,end))
    return words

if __name__=='__main__':
    import sys
    folder=Path(sys.argv[1])
    language=sys.argv[2] if len(sys.argv)>2 else 'english'
    (folder/f'{language}.json').write_text(json.dumps(verification_words(folder,language)),'utf8')
