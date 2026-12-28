"""Extract questions, variables, documents and field mappings from the
docassemble-MODivorceForms YAML files into a JSON file for the docs build."""
import glob, json, os, re, sys, zipfile
import yaml

PKG = sys.argv[1]  # .../docassemble/MODivorceForms
OUT = sys.argv[2]
QDIR = os.path.join(PKG, "data/questions")
TDIR = os.path.join(PKG, "data/templates")

MODIFIERS = {
    "datatype", "required", "choices", "code", "show if", "hide if", "js show if", "js hide if",
    "default", "help", "hint", "input type", "maxlength", "minlength", "min", "max", "step",
    "note", "html", "raw html", "validate", "exclude", "none of the above", "disable others",
    "under text", "label above field", "grid", "item grid", "shuffle", "address autocomplete",
    "uncheck others", "all of the above", "css class", "rows", "accept", "object labeler",
    "help generator", "field metadata", "disabled", "enable if", "disable if", "inline width",
    "label", "field", "show if empty", "maximum image size", "image upload type", "persistent",
    "private", "allow privileges", "allow users", "currency symbol", "object", "permissions",
    "file css class", "label css class", "content", "server side", "action", "uncheck others",
    "js disable if", "js enable if", "aria label", "temporary",
}

VAR_RE = re.compile(r"(?<![\w.'\"])([A-Za-z_]\w*)((?:\[[^\[\]]*\]|\.[A-Za-z_]\w*)*)(\s*\()?")


def split_blocks(path):
    text = open(path, encoding="utf-8").read()
    lines = text.split("\n")
    blocks, cur, start = [], [], 1
    for n, line in enumerate(lines, 1):
        if re.match(r"^---\s*$", line):
            blocks.append((start, "\n".join(cur)))
            cur, start = [], n + 1
        else:
            cur.append(line)
    blocks.append((start, "\n".join(cur)))
    return blocks


def s(v):
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def clean(t, n=400):
    t = re.sub(r"\s+", " ", s(t)).strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def summarize_choices(ch):
    if ch is None:
        return ""
    if isinstance(ch, dict) and "code" in ch:
        return "(built by code: " + clean(ch["code"], 80) + ")"
    out = []
    if isinstance(ch, list):
        for c in ch:
            if isinstance(c, dict):
                if "label" in c:
                    out.append(f"{c.get('label')} = {c.get('value', c.get('label'))}")
                else:
                    for k, v in c.items():
                        if k not in ("default", "help", "image"):
                            out.append(f"{k} = {v}")
            else:
                out.append(str(c))
    elif isinstance(ch, dict):
        out = [f"{k} = {v}" for k, v in ch.items()]
    else:
        out = [str(ch)]
    return "; ".join(out)


def field_var_and_label(item):
    if not isinstance(item, dict):
        return None, None
    if "field" in item:
        return item["field"], item.get("label", "")
    for k, v in item.items():
        if k in MODIFIERS:
            continue
        if isinstance(v, str) and re.match(r"^[A-Za-z_][\w\.\[\]'\" ]*$", v.strip()):
            return v.strip(), k
    return None, None


def var_chains(expr):
    """Return variable-like chains in an expression, dropping method calls."""
    res = []
    # showifdef('a.b') / defined("a.b") name a variable inside quotes
    expr = re.sub(r"\b(?:showifdef|defined)\(\s*['\"]([^'\"]+)['\"]", r"(\1", expr or "")
    for m in VAR_RE.finditer(expr):
        root, chain, call = m.group(1), m.group(2), m.group(3)
        full = root + chain
        if call:
            # drop the trailing .method of a call (name.full() -> name)
            full = re.sub(r"\.[A-Za-z_]\w*$", "", full) if chain else ""
            if not full:
                continue
        res.append(full)
    return res


def norm(v):
    """Normalise list indices so children[0] and children[i] compare equal."""
    v = v.replace('"', "'")
    v = re.sub(r"\[(\d+|i|j|k|l|m|n)\]", "[i]", v)
    v = re.sub(r"\s+", "", v)
    return v


questions, code_blocks, attachments, templates, objects, data_blocks = [], [], [], [], [], []
assigned = {}  # var -> list of (file, line, id)

for path in sorted(glob.glob(os.path.join(QDIR, "*.yml"))):
    fname = os.path.basename(path)
    for line, body in split_blocks(path):
        if not body.strip():
            continue
        try:
            b = yaml.safe_load(body)
        except Exception:
            continue
        if not isinstance(b, dict):
            continue
        bid = s(b.get("id", ""))
        generic = s(b.get("generic object", ""))
        cond = s(b.get("if", ""))
        # objects
        for key in ("objects",):
            if key in b and isinstance(b[key], list):
                for o in b[key]:
                    if isinstance(o, dict):
                        for k, v in o.items():
                            objects.append(dict(file=fname, line=line, var=k, cls=s(v), generic=generic))
                            assigned.setdefault(norm(k), []).append((fname, line, bid or "objects block"))
        if "variable name" in b and "attachment" not in b:
            data_blocks.append(dict(file=fname, line=line, var=b["variable name"], id=bid))
            assigned.setdefault(norm(b["variable name"]), []).append((fname, line, bid or "data block"))
        if "template" in b and "content" in b:
            templates.append(dict(file=fname, line=line, name=s(b["template"]), id=bid,
                                  subject=clean(b.get("subject", ""), 200),
                                  content=clean(b.get("content", ""), 300), generic=generic))
        if "attachment" in b or "attachments" in b:
            atts = b.get("attachment") or b.get("attachments")
            if isinstance(atts, dict):
                atts = [atts]
            for a in atts or []:
                fields = []
                fl = a.get("fields") or []
                if isinstance(fl, dict):
                    fl = [{k: v} for k, v in fl.items()]
                for f in fl:
                    if isinstance(f, dict):
                        for k, v in f.items():
                            fields.append(dict(pdf_field=s(k), expr=s(v).strip()))
                attachments.append(dict(
                    file=fname, line=line, id=bid, name=clean(a.get("name", ""), 200),
                    filename=clean(a.get("filename", ""), 120), variable=s(a.get("variable name", "")),
                    pdf=s(a.get("pdf template file", "")), docx=s(a.get("docx template file", "")),
                    fields=fields))
        if "question" in b:
            q = dict(file=fname, line=line, id=bid, generic=generic, cond=cond,
                     question=clean(b["question"], 250), subquestion=clean(b.get("subquestion", ""), 300),
                     event=s(b.get("event", "")), fields=[])
            fl = b.get("fields")
            if isinstance(fl, dict):
                fl = [fl]
            for item in fl or []:
                var, label = field_var_and_label(item)
                if var:
                    q["fields"].append(dict(var=var, label=clean(label, 250),
                                            datatype=s(item.get("datatype", item.get("input type", "text"))),
                                            choices=clean(summarize_choices(item.get("choices", item.get("code") if item.get("datatype") in ("checkboxes", "radio", "dropdown", "combobox", "object", "object_radio", "object_checkboxes") else None)), 500),
                                            showif=clean(item.get("show if", item.get("js show if", "")), 200),
                                            help=clean(item.get("help", ""), 300)))
            for key, dt in (("yesno", "yes/no button"), ("noyes", "no/yes button"), ("field", "button / choice"),
                            ("continue button field", "continue button"), ("signature", "signature")):
                if key in b and isinstance(b[key], str):
                    q["fields"].append(dict(var=b[key], label=q["question"], datatype=dt,
                                            choices=clean(summarize_choices(b.get("buttons", b.get("choices"))), 300),
                                            showif="", help=""))
            if "event" in b:
                pass
            for f in q["fields"]:
                assigned.setdefault(norm(f["var"]), [])
            questions.append(q)
        if "code" in b and "question" not in b and isinstance(b["code"], str):
            sets = []
            for ln in b["code"].split("\n"):
                m = re.match(r"^\s*([A-Za-z_][\w\.]*(?:\[[^\]]*\])*(?:\.[\w]+|\[[^\]]*\])*)\s*=(?!=)", ln)
                if m:
                    sets.append(m.group(1))
            code_blocks.append(dict(file=fname, line=line, id=bid, generic=generic, sets=sorted(set(sets)),
                                    mandatory=bool(b.get("mandatory")), event=s(b.get("event", "")),
                                    snippet=clean(b["code"], 200)))
            for v in set(sets):
                assigned.setdefault(norm(v), []).append((fname, line, bid or "code block"))

# DOCX templates: extract jinja expressions
docx_vars = []
for path in sorted(glob.glob(os.path.join(TDIR, "*.docx"))):
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    text = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))
    text = text.replace("&quot;", '"').replace("&apos;", "'").replace("&amp;", "&").replace("&gt;", ">").replace("&lt;", "<")
    text = text.replace("“", '"').replace("”", '"').replace("’", "'")
    exprs = re.findall(r"\{\{(.*?)\}\}|\{%[a-z]?(.*?)%\}", text, re.S)
    found = {}
    for a, c in exprs:
        e = a or c
        for v in var_chains(e):
            found[v] = found.get(v, 0) + 1
    docx_vars.append(dict(template=os.path.basename(path), vars=found))

json.dump(dict(questions=questions, code_blocks=code_blocks, attachments=attachments, templates=templates,
               objects=objects, data_blocks=data_blocks, docx_vars=docx_vars,
               assigned={k: v for k, v in assigned.items()}),
          open(OUT, "w"), indent=1, ensure_ascii=False)
print(len(questions), "questions;", sum(len(q["fields"]) for q in questions), "fields;",
      len(attachments), "attachments;", sum(len(a["fields"]) for a in attachments), "doc fields;",
      len(templates), "templates;", len(code_blocks), "code blocks")
