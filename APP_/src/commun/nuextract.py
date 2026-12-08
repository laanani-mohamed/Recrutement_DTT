"""Moteur NuExtract3 (GGUF, CPU) : texte (CV ou offre) -> JSON selon un gabarit."""

import json
import re
import time

import fitz
from huggingface_hub import hf_hub_download
from jinja2.sandbox import ImmutableSandboxedEnvironment
from llama_cpp import Llama, LlamaGrammar

import config

_TYPES = {"verbatim-string", "string", "integer", "number", "date", "date-time",
          "time", "country", "currency", "email", "boolean"}


# ---------------------------------------------------------------- PDF

def parse_pages(spec, n_pages):
    """'1' | '1-2' | '1,3,5-6' | 'all' -> liste de numéros de page (à partir de 1)."""
    if str(spec).strip().lower() == "all":
        return list(range(1, n_pages + 1))
    pages = []
    for part in str(spec).split(","):
        part = part.strip()
        if "-" in part:
            a, b = map(int, part.split("-"))
            pages.extend(range(a, b + 1))
        elif part:
            pages.append(int(part))
    hors = [p for p in pages if not 1 <= p <= n_pages]
    if hors:
        raise ValueError(f"Pages {hors} hors limites (le PDF a {n_pages} pages)")
    return pages


def texte_pdf(pdf_path, pages="all"):
    with fitz.open(pdf_path) as doc:
        liste = parse_pages(pages, len(doc))
        texte = "\n".join(doc[p - 1].get_text() for p in liste)
        return texte, liste, len(doc)


# ---------------------------------------------------------------- gabarit -> JSON Schema

def _to_schema(t):
    if isinstance(t, dict):
        return {"type": "object",
                "properties": {k: _to_schema(v) for k, v in t.items()},
                "required": list(t.keys()), "additionalProperties": False}
    if isinstance(t, list):
        if len(t) == 1 and (isinstance(t[0], dict) or t[0] in _TYPES):
            return {"type": "array", "items": _to_schema(t[0])}
        if len(t) == 1 and isinstance(t[0], list):
            return {"type": "array", "items": {"enum": t[0]}}
        return {"enum": t + [None]}
    base = {"integer": "integer", "number": "number", "boolean": "boolean"}.get(t, "string")
    return {"type": [base, "null"]}


def _parse_json(txt):
    txt = txt.strip().strip("`").removeprefix("json").strip()
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        debut, fin = txt.find("{"), txt.rfind("}")
        return json.loads(txt[debut:fin + 1])


# ---------------------------------------------------------------- modèle

class NuExtract:
    def __init__(self):
        t0 = time.perf_counter()
        chemin = hf_hub_download(repo_id=config.REPO_ID, filename=config.FICHIER_MODELE)
        self.llm = Llama(
            model_path=chemin,
            n_ctx=config.N_CTX,
            n_gpu_layers=config.N_GPU_LAYERS,
            n_threads=config.N_THREADS,
            n_batch=config.N_BATCH,
            verbose=False,
        )
        # Les balises {% generation %} sont propres à transformers : Jinja standard ne les lit pas.
        src = re.sub(r"\{%-?\s*(end)?generation\s*-?%\}", "",
                     self.llm.metadata["tokenizer.chat_template"])
        env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True,
                                            extensions=["jinja2.ext.loopcontrols"])
        env.globals["raise_exception"] = self._raise
        self.gabarit_chat = env.from_string(src)
        print(f"[modele] chargé en {time.perf_counter() - t0:.1f} s")

    @staticmethod
    def _raise(msg):
        raise Exception(msg)

    def extraire(self, texte, schema, max_tokens=None, instructions=None, temperature=0.2):
        """Renvoie (data, stats). Lève ValueError si le texte dépasse le contexte."""
        max_tokens = max_tokens or config.MAX_TOKENS
        t0 = time.perf_counter()
        prompt = self.gabarit_chat.render(
            messages=[{"role": "user", "content": [{"type": "text", "text": texte}]}],
            template=json.dumps(schema, indent=4, ensure_ascii=False),
            instructions=instructions,
            enable_thinking=False,
            add_generation_prompt=True,
        )
        n_prompt = len(self.llm.tokenize(prompt.encode("utf-8")))
        if n_prompt + max_tokens > self.llm.n_ctx():
            raise ValueError(f"Trop long : {n_prompt} tokens de prompt + {max_tokens} de sortie "
                             f"> contexte {self.llm.n_ctx()}.")

        grammar = (LlamaGrammar.from_json_schema(json.dumps(_to_schema(schema)), verbose=False)
                   if config.USE_GRAMMAR else None)
        out = self.llm.create_completion(prompt, max_tokens=max_tokens,
                                         temperature=temperature, grammar=grammar)

        if out["choices"][0]["finish_reason"] == "length":
            raise ValueError("Sortie coupée (max_tokens atteint) : JSON incomplet.")

        data = _parse_json(out["choices"][0]["text"])
        stats = {"tokens_prompt": n_prompt,
                 "tokens_sortie": out["usage"]["completion_tokens"],
                 "temps_s": round(time.perf_counter() - t0, 2)}
        return data, stats
