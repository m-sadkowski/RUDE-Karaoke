"""Download RUDE Karaoke model files from pinned revisions on Hugging Face."""
import hashlib
from pathlib import Path
import tempfile
from urllib.request import urlopen

MODELS = Path(__file__).resolve().parent / "models"
COVER = "Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/2c4055b12046f11709e9df2c122e59ffbdc2f900"
VOCAL = "seanghay/uvr_models/resolve/6f4fc0cfb0717c9033ffed12471a53008f145b20"
WHISPER = "Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120"
EN = "Xenova/wav2vec2-base-960h/resolve/a19f851b3d42865797e410752b4c570c871e4825"
PL = "XDcobra/wav2vec2-large-xlsr-53-polish-ONNX/resolve/c420ac06eb77821c07b20687108f2508ceea7d52"

# Local path, remote path, expected SHA-256
FILES = [
    ("covers/model.onnx", f"{COVER}/onnx/model_quantized.onnx", "66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc"),
    ("covers/tokenizer.json", f"{COVER}/tokenizer.json", "b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441"),
    ("vocal.onnx", f"{VOCAL}/Kim_Vocal_2.onnx", "ce74ef3b6a6024ce44211a07be9cf8bc6d87728cc852a68ab34eb8e58cde9c8b"),
    ("whisper/config.json", f"{WHISPER}/config.json", "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
    ("whisper/model.bin", f"{WHISPER}/model.bin", "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
    ("whisper/tokenizer.json", f"{WHISPER}/tokenizer.json", "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    ("whisper/vocabulary.txt", f"{WHISPER}/vocabulary.txt", "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
    ("english.json", f"{EN}/vocab.json", "4178db26b3c7570f6a47f14ac6a1c7b32950b8c2800fb097287e53776934f1c5"),
    ("english.onnx", f"{EN}/onnx/model_quantized.onnx", "cd5040c147381580ed73258143dd8e0c28e800a09e74ee42ee2b3e8cb4d760a3"),
    ("polish.LICENSE", f"{PL}/LICENSE", "609e2cb599f84aaa41d8ef29d8fdb04d164fab22e8d9292ca34a599d0f56a338"),
    ("polish.json", f"{PL}/vocab.json", "7e9b95fe2a6f6f038a84d85b460bdde230ce351a6e2177e8466c1de8e835a027"),
    ("polish.onnx", f"{PL}/onnx/model_int8.onnx", "49fff02709e585a98e3fc64c403f5c8a43b8a2224ab46e8ef256a10d4c26f2bb"),
]


def ensure_file(name, remote, expected):
    target = MODELS / name
    if target.is_file():
        with target.open("rb") as current:
            if hashlib.file_digest(current, "sha256").hexdigest() == expected:
                print(f"OK  {name}")
                return
        raise ValueError(f"{target} ma inną sumę SHA-256. Przenieś go do kopii zapasowej i ponów próbę.")

    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"Pobieranie  {name}", flush=True)
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        part = Path(temp) / "download.part"
        with urlopen(f"https://huggingface.co/{remote}", timeout=90) as response, part.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != expected:
            raise ValueError(f"Błędna suma SHA-256 dla {name}. Ponów pobieranie.")
        part.rename(target)


if __name__ == "__main__":
    for entry in FILES:
        try:
            ensure_file(*entry)
        except (OSError, ValueError) as error:
            raise SystemExit(f"Błąd przy {entry[0]} — {error}") from error
    print("Modele gotowe.")
