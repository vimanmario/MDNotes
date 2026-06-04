"""
MDNotes – FastAPI backend
Ruleaza: uvicorn main:app --reload --port 8000
"""

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from pathlib import Path
import configparser
import re
import json

# ── Directoare ────────────────────────────────────────────────────────────────
# pe macOS: /Users/numele_tau/MDNotes
# pe Windows: C:\Users\numele_tau\MDNotes
BASE_DIR = Path.home() / "Documents" / "MDNotes"
NOTES_DIR   = BASE_DIR / "notes"
CONFIG_FILE = BASE_DIR / "app.ini"
RELATIONS_FILE = BASE_DIR / "relations.json"
LEGACY_DEMO_NOTES = {
    "Introducere.md",
    "Python_Bazele.md",
    "FastAPI_Intro.md",
}

def ensure_dirs():
    BASE_DIR.mkdir(exist_ok=True)
    NOTES_DIR.mkdir(exist_ok=True)
    _remove_legacy_demo_notes()
    # Ensure relations file exists
    if not RELATIONS_FILE.exists():
        RELATIONS_FILE.write_text("{}", encoding="utf-8")

def _remove_legacy_demo_notes():
    for fname in LEGACY_DEMO_NOTES:
        p = NOTES_DIR / fname
        if p.exists():
            p.unlink()

ensure_dirs()

# ── Config helpers ────────────────────────────────────────────────────────────
def load_config() -> dict:
    cfg = configparser.ConfigParser()
    if CONFIG_FILE.exists():
        cfg.read(CONFIG_FILE, encoding="utf-8")
    return {
        "name":        cfg.get("user", "name",        fallback=""),
        "email":       cfg.get("user", "email",       fallback=""),
        "publish_url": cfg.get("user", "publish_url", fallback=""),
        "publish_key": cfg.get("user", "publish_key", fallback=""),
    }

def save_config(data: dict):
    cfg = configparser.ConfigParser()
    cfg["user"] = data
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        cfg.write(f)

def slug_to_title(stem: str) -> str:
    return stem.replace("_", " ").replace("-", " ")

def title_to_slug(title: str) -> str:
    return re.sub(r"[^\w\-]", "_", title.strip())


# ── Relations persistence ───────────────────────────────────────────
def load_relations() -> dict:
    try:
        if not RELATIONS_FILE.exists():
            return {}
        return json.loads(RELATIONS_FILE.read_text(encoding="utf-8") or "{}")
    except Exception:
        return {}

def save_relations(data: dict):
    RELATIONS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

# ── FastAPI app ───────────────────────────────────────────────────────────────
app = FastAPI(title="MDNotes API", version="1.0.0")

# Static files (JS, CSS daca vor fi adaugate)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

# ── SPA entry point ───────────────────────────────────────────────────────────
@app.get("/", response_class=FileResponse)
def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")

# ── Profile ───────────────────────────────────────────────────────────────────
@app.get("/api/profile")
def get_profile():
    return load_config()

class ProfileModel(BaseModel):
    name: str = ""
    email: str = ""
    publish_url: str = ""
    publish_key: str = ""

@app.post("/api/profile")
def set_profile(data: ProfileModel):
    save_config(data.model_dump())
    return {"ok": True}

# ── Notes list ────────────────────────────────────────────────────────────────
@app.get("/api/notes")
def list_notes():
    files = sorted(NOTES_DIR.glob("*.md"), key=lambda p: p.stem.lower())
    return [
        {"slug": p.stem, "title": slug_to_title(p.stem)}
        for p in files
    ]

# ── Note CRUD ─────────────────────────────────────────────────────────────────
@app.get("/api/notes/{slug}")
def get_note(slug: str):
    path = NOTES_DIR / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Nota nu exista")
    return {
        "slug":    slug,
        "title":   slug_to_title(slug),
        "content": path.read_text(encoding="utf-8"),
    }

class NoteModel(BaseModel):
    content: str

@app.put("/api/notes/{slug}")
def update_note(slug: str, data: NoteModel):
    path = NOTES_DIR / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Nota nu exista")
    path.write_text(data.content, encoding="utf-8")
    return {"ok": True}

class NewNoteModel(BaseModel):
    title: str
    content: str = ""

@app.post("/api/notes")
def create_note(data: NewNoteModel):
    slug = title_to_slug(data.title)
    path = NOTES_DIR / f"{slug}.md"
    if path.exists():
        raise HTTPException(409, "Exista deja o nota cu acest nume")
    content = data.content or f"# {data.title}\n\nScrie continutul aici...\n"
    path.write_text(content, encoding="utf-8")
    return {"slug": slug, "title": slug_to_title(slug)}

@app.delete("/api/notes/{slug}")
def delete_note(slug: str):
    path = NOTES_DIR / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Nota nu exista")
    path.unlink()
    return {"ok": True}

@app.get("/api/notes/{slug}/backlinks")
def get_backlinks(slug: str):
    """Returneaza notele care contin [[slug]] sau [[titlu]] in continut."""
    path = NOTES_DIR / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Nota nu exista")
    title = slug_to_title(slug)
    results = []
    for p in NOTES_DIR.glob("*.md"):
        if p.stem == slug:
            continue
        content = p.read_text(encoding="utf-8")
        import re
        refs = re.findall(r'\[\[([^\]]+)\]\]', content)
        for ref in refs:
            ref_slug = title_to_slug(ref.strip())
            if ref_slug == slug or ref.strip().lower() == title.lower():
                results.append({"slug": p.stem, "title": slug_to_title(p.stem)})
                break
    return results


# ── Relations API ───────────────────────────────────────────────────
class RelationItem(BaseModel):
    target: str
    type: str = ""


@app.get("/api/notes/{slug}/relations")
def get_relations(slug: str):
    path = NOTES_DIR / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Nota nu exista")
    rels = load_relations().get(slug, [])
    return rels


@app.post("/api/notes/{slug}/relations")
def add_relation(slug: str, data: RelationItem):
    path = NOTES_DIR / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Nota nu exista")
    rels = load_relations()
    lst = rels.get(slug, [])
    # avoid duplicates (same target and type)
    for r in lst:
        if r.get("target") == data.target and (r.get("type") or "") == (data.type or ""):
            return {"ok": True}
    item = {"target": data.target}
    if data.type:
        item["type"] = data.type
    lst.append(item)
    rels[slug] = lst
    save_relations(rels)
    return {"ok": True}


@app.put("/api/notes/{slug}/relations")
def set_relations(slug: str, data: list[RelationItem]):
    path = NOTES_DIR / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Nota nu exista")
    rels = load_relations()
    normalized = []
    for r in data:
        item = r.model_dump() if hasattr(r, 'model_dump') else r
        item = {k: v for k, v in item.items() if k != "type" or v}
        normalized.append(item)
    rels[slug] = normalized
    save_relations(rels)
    return {"ok": True}


@app.delete("/api/notes/{slug}/relations/{target}")
def delete_relation(slug: str, target: str):
    path = NOTES_DIR / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Nota nu exista")
    rels = load_relations()
    lst = rels.get(slug, [])
    newlst = [r for r in lst if r.get("target") != target]
    rels[slug] = newlst
    save_relations(rels)
    return {"ok": True}


# ── Graph endpoint ──────────────────────────────────────────────────
@app.get("/api/graph")
def get_graph():
    # Nodes = all notes
    files = sorted(NOTES_DIR.glob("*.md"), key=lambda p: p.stem.lower())
    nodes = [{"id": p.stem, "label": slug_to_title(p.stem)} for p in files]

    edges = []
    # add explicit relations
    rels = load_relations()
    relation_map = {}
    for src, lst in rels.items():
        for r in lst:
            tgt = r.get("target")
            if not tgt:
                continue
            relation_map[(src, tgt)] = r.get("type") or ""

    seen_pairs = set()
    for (src, tgt), rel_type in relation_map.items():
        reverse_key = (tgt, src)
        pair_key = tuple(sorted([src, tgt]))
        if reverse_key in relation_map and pair_key not in seen_pairs:
            edge = {"from": src, "to": tgt, "bidirectional": True}
            if rel_type:
                edge["type"] = rel_type
            else:
                reverse_type = relation_map.get(reverse_key, "")
                if reverse_type:
                    edge["type"] = reverse_type
            edges.append(edge)
            seen_pairs.add(pair_key)
            continue

        if pair_key in seen_pairs:
            continue

        edge = {"from": src, "to": tgt}
        if rel_type:
            edge["type"] = rel_type
        edges.append(edge)
        seen_pairs.add(pair_key)

    # add wikilinks discovered in content as edges of type 'wikilink'
    for p in files:
        content = p.read_text(encoding="utf-8")
        refs = re.findall(r'\[\[([^\]]+)\]\]', content)
        for ref in refs:
            tgt = title_to_slug(ref.strip())
            if tgt and (NOTES_DIR / f"{tgt}.md").exists():
                edges.append({"from": p.stem, "to": tgt, "type": "wikilink"})

    return {"nodes": nodes, "edges": edges}


# ── Publish (stub) ────────────────────────────────────────────────────────────
@app.post("/api/notes/{slug}/publish")
def publish_note(slug: str):
    path = NOTES_DIR / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Nota nu exista")
    # TODO: implementare publicare pe server extern
    return {"ok": False, "message": "Publicare în curs de implementare"}
