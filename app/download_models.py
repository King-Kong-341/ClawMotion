"""Downloads speech recognition from Hugging Face (about 660 MB, once) and checks every file against its checksum."""
import hashlib, os, pathlib, sys, urllib.request

W = pathlib.Path(__file__).resolve().parent / "models"
P = "https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx/resolve/14bad591109f9512ad41f964d38c55b3c5d4a67e/"
S = "https://huggingface.co/istupakov/silero-vad-onnx/resolve/4eb445749f1adca3812a6a971e870c7d344d733d/"
FILES = [
    ("parakeet/config.json", P, "eaab520009b972fb278a2ecdadb80661031aac7d14cda8b23b6a89eefe1ddd1c"),
    ("parakeet/vocab.txt", P, "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d"),
    ("parakeet/nemo128.onnx", P, "52a876971ab68a567d3654ae5790234601146ca2808381204e00fdc5b99a3c07"),
    ("parakeet/decoder_joint-model.int8.onnx", P, "4a4a463225c6fb65618ce2d26b4a38e825a372a170b7dcbc1cd23a3e6d6dc5b0"),
    ("parakeet/encoder-model.int8.onnx", P, "9aae7296cc0207f48dab8f983a8a359ec21cf7bdc224d0e70af1a817681cc441"),
    ("silero/config.json", S, "1094039d370c82889582ba739a3d1caac5754c8b3a17a66a534200c9f72086e2"),
    ("silero/silero_vad.onnx", S, "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"),
]


def checksum(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(name, src, wanted):
    target = W / name
    if target.exists() and checksum(target) == wanted:
        return
    target.parent.mkdir(parents=True, exist_ok=True); partial = target.with_suffix(".part"); h = hashlib.sha256(); there = 0; said = -1
    with urllib.request.urlopen(src + target.name, timeout=60) as r, open(partial, "wb") as f:
        big = int(r.headers.get("Content-Length") or 0)
        while b := r.read(1 << 20):
            f.write(b); h.update(b); there += len(b)
            if big > 50_000_000 and there * 10 // big != said:
                said = there * 10 // big; print(f"  {said * 10} %", flush=True)
    if h.hexdigest() != wanted:
        partial.unlink(); raise SystemExit(f"{name}: The file is damaged or was changed. Please try again.")
    os.replace(partial, target)


if __name__ == "__main__":
    for d in FILES:
        print(d[0], flush=True); fetch(*d)
