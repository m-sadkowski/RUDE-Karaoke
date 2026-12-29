import json, re, unicodedata
import numpy as np
import parselmouth
from scipy.io import wavfile

def normalize(word):
    return re.sub('[^a-z0-9]', '', unicodedata.normalize('NFD',word.lower().replace('ł','l')))

def matching_runs(given, heard):
    # Global alignment: account for every chorus in order, even after omissions.
    if len(given)*len(heard)>45000000:
        raise ValueError('Tekst jest za długi. Sprawdź, czy nie zawiera nadmiarowych powtórzeń.')
    columns = np.arange(len(heard)+1,dtype=np.int32)
    letters = np.array(list(heard))
    scores = np.empty((len(given)+1,len(columns)),dtype=np.int32)
    scores[0] = -2*columns
    for i,char in enumerate(given,1):
        previous = scores[i-1]
        row = scores[i]
        row[0] = -2*i
        diagonal = previous[:-1]+np.where(letters==char,3,-3)
        row[1:] = np.maximum(previous[1:]-2,diagonal)
        row[:] = np.maximum.accumulate(row+2*columns)-2*columns
    i,j = len(given),len(heard)
    runs = []
    while i and j:
        if given[i-1]==heard[j-1] and scores[i,j]==scores[i-1,j-1]+3:
            if runs and runs[-1][0]==i and runs[-1][1]==j:
                runs[-1] = (i-1,j-1,runs[-1][2]+1)
            else:
                runs.append((i-1,j-1,1))
            i-=1
            j-=1
        elif scores[i,j]==scores[i-1,j]-2:
            i-=1
        elif scores[i,j]==scores[i,j-1]-2:
            j-=1
        else:
            i-=1
            j-=1
    return reversed(runs)

def evidence(given,words):
    heard, times = '', []
    for word,start,end in words:
        normalized = normalize(word)
        if end<=start or not normalized:
            continue
        heard += normalized
        times.extend(np.linspace(max(start,end-2.0),end,len(normalized),endpoint=False))
    result = {}
    for a,b,n in matching_runs(given,heard):
        if n>=4:
            for j in range(n):
                result[a+j] = (float(times[b+j]),min(n,12))
    return result

def analyze(text,words,duration,alternatives=(),activity=None):
    tokens = [(i,word) for i,line in enumerate(text.splitlines()) for word in line.split()]
    if not tokens:
        raise ValueError('Wklej tekst piosenki')
    offsets = [0]
    for _,word in tokens:
        offsets.append(offsets[-1]+max(1,len(normalize(word))))
    given = ''.join(normalize(w) or '#' for _,w in tokens)
    sources = [evidence(given,source) for source in [words,*alternatives]]
    # Select a maximum-confidence chain with enough time for intervening syllables.
    candidates = []
    for index,(line,word) in enumerate(tokens):
        start,end = offsets[index:index+2]
        group = []
        for source in sources:
            matched = [k for k in range(start,end) if k in source]
            if not matched:
                continue
            k = matched[0]
            t,strength = source[k]
            t = max(0,t-.065*(k-start))
            if t<duration:
                group.append((t,strength/12+len(matched)/(end-start)))
        for t,weight in group:
            agreement = sum(abs(t-other)<.55 for other,_ in group)-1
            candidates.append((index,t,weight+agreement*1.6))
    if not candidates:
        return [],1.0,0
    best = np.zeros(len(candidates))
    parent = [-1]*len(candidates)
    for i,(index,t,weight) in enumerate(candidates):
        best[i]=weight
        for j in range(i):
            prev,when,_ = candidates[j]
            if index<=prev or when>=t:
                continue
            distance = offsets[index]-offsets[prev]
            if t-when<max(.045*(index-prev),.023*distance):
                continue
            # A long jump over active vocals is less likely than an instrumental break.
            penalty = 0
            if activity is not None and t-when>2+distance*.2:
                sung = activity[int(t*10)]-activity[int(when*10)]
                penalty = max(0,sung-1.5-distance*.16)
            score = best[j]+weight-penalty
            if score>best[i]:
                best[i],parent[i] = score,j
    anchors = {}
    i = best.argmax()
    while i>=0:
        index,t,_ = candidates[i]
        anchors[offsets[index]]=t
        i = parent[i]
    x = sorted(anchors)
    y = [anchors[k] for k in x]
    rate = np.clip((y[-1]-y[0])/max(1,x[-1]-x[0]),.045,.22)
    if x[0]>0:
        y.insert(0,max(0,y[0]-x[0]*rate))
        x.insert(0,0)
    y.append(min(duration,y[-1]+(len(given)-x[-1])*rate))
    x.append(len(given))
    starts = np.interp(offsets,x,y)
    lines = []
    supported = []
    for i,(line,word) in enumerate(tokens):
        if not i or tokens[i-1][0]!=line:
            lines.append([])
            supported.append(0)
        supported[-1]+=int(offsets[i] in anchors)
        stop = min(starts[i+1],starts[i]+max(.35,(offsets[i+1]-offsets[i])*.16))
        lines[-1].append([word,round(starts[i],3),round(stop,3)])
    weak = 0
    for i,(line,count) in enumerate(zip(lines,supported)):
        span = line[-1][2]-line[0][1]
        gap = 0
        if activity is not None and i:
            gap = activity[int(line[0][1]*10)]-activity[int(lines[i-1][-1][2]*10)]
        if gap>3 or count<len(line)*.3 or span<.09*len(line) or span>max(12,len(line)*1.8):
            weak+=1
    return lines, weak/len(lines), len(anchors)/len(tokens)

def validate(lines,weak,coverage):
    if not lines or coverage<.22 or weak>.45:
        raise ValueError('Za mało zgodnych słów po ponownej analizie. Sprawdź tekst i powtórzenia.')
    if any(line[-1][2]-line[0][1]<.045*len(line) for line in lines):
        raise ValueError('Nie udało się rozłożyć wersów w czasie. Sprawdź liczbę powtórzeń.')
    return lines

def align(text,words,duration):
    return validate(*analyze(text,words,duration))

def verification_language(text,detected=None):
    # Avoid ambiguous words such as "i", "do" and "to" in Polish and English.
    polish = set("ale bo co czy dla jak jest juz kiedy ktory mam mnie moj na nie od po przez sie tak tylko w wiec za ze z".split())
    english = set("an and are but cant for from have in is it its just me my of on that the this was with you your".split())
    tokens = [normalize(word) for word in text.split()]
    pl = sum(word in polish for word in tokens)+len(re.findall(r'[ąćęłńóśźż]',text.lower()))
    en = sum(word in english for word in tokens)
    if pl>=2 and pl>en:
        return 'polish'
    if en>=2 and en>pl:
        return 'english'
    return {'pl':'polish','en':'english'}.get(detected)

def build(folder,text,words,progress=None,detected=None):
    rate,voice = wavfile.read(folder/'voice.wav')
    duration = len(voice)/rate
    if progress:
        from prepare import transcribe
        from check_audio import verification_words
        alternatives = []
        block = rate//10
        frames = voice[:len(voice)//block*block].reshape(-1,block)
        rms = np.sqrt(np.mean(frames**2,axis=1))
        active = rms>max(.002,np.percentile(rms,90)*.12)
        activity = np.r_[0,np.cumsum(active)/10]
        def candidate(primary,others=()):
            return analyze(text,primary,duration,others,activity)
        candidates = [candidate(words)]
        language = verification_language(text,detected)
        if language:
            label = 'polski' if language=='polish' else 'angielski'
            progress(f'Weryfikacja wokalu · Wav2Vec2 ({label})',93)
            alternatives.append(verification_words(folder,language))
            candidates.insert(0,candidate(words,alternatives))
        def quality(candidate):
            lines,weak,coverage = candidate
            return coverage-weak
        result = max(candidates,key=quality)
        if result[1]>0 or result[2]<.78:
            progress('Sprawdzanie niepewnych wersów',95)
            retry = transcribe(folder,progress,text,retry=True)
            candidates.append(candidate(retry,alternatives))
            candidates.append(candidate(words,alternatives+[retry]))
            result = max(candidates,key=quality)
        progress('Walidacja tekstu i nut',99)
        lines = validate(*result)
    else:
        lines = align(text,words,duration)
    pitch = parselmouth.Sound(voice,sampling_frequency=rate).to_pitch(time_step=.05,pitch_floor=75,pitch_ceiling=650)
    hz = pitch.selected_array['frequency']
    notes = []
    for t,f in zip(pitch.xs(),hz):
        if f and any(line[0][1]-.1<=t<=line[-1][2]+.1 for line in lines):
            notes.append([round(t,3),round(69+12*np.log2(f/440),2)])
    return dict(lines=lines,notes=notes,duration=duration)

if __name__=='__main__':
    from pathlib import Path
    import sys
    folder = Path(sys.argv[1])
    data = build(folder,Path('outputs/przyklad.txt').read_text('utf8'),json.loads((folder/'words.json').read_text('utf8')))
    print(len(data['notes']),[line[0][1] for line in data['lines']])
