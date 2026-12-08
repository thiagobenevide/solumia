"""Research library manager: resolve, download, rename and index the papers in catalog.toml.

Usage (through infra/scripts/papers):
  papers sync [--problem ID] [--no-browser]   resolve, file stray PDFs, download missing, index
  papers add "TITLE" --problem ID [--why TEXT]  append a paper to the catalog and sync it
  papers find "QUERY"                          search arXiv and OpenAlex, print candidates
  papers status                                downloaded / missing per problem
  papers login [URL]                           visible browser profile, to sign in once
  papers library [--problem ID] [--dry-run]    send the PDFs to the app library, one folder per
                                               problem area (shelf.toml); needs SOLUMIA_URL/TOKEN

Download order: arXiv PDF, OpenAlex open-access PDF, then a headless browser (Playwright) with
the profile in $AGENT_DATA/research/browser-profile (sign-ins from `login`).
"""

import argparse
import difflib
import json
import os
import re
import shutil
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATALOG = ROOT / "catalog.toml"
STATE = ROOT / "resolved.json"
SHELF = ROOT / "shelf.toml"
LEGACY_DIRS = [ROOT.parent / "pdfs", ROOT]
UNSORTED = ROOT / "unsorted"
AGENT_DATA = Path(os.environ.get("AGENT_DATA", str(Path.home() / "agent-data")))
BROWSER_PROFILE = AGENT_DATA / "research" / "browser-profile"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) research-library/1.0"
ARXIV_API = "http://export.arxiv.org/api/query"
OPENALEX_API = "https://api.openalex.org/works"
ATOM = "{http://www.w3.org/2005/Atom}"
MATCH_TITLE = 0.88
MATCH_FILE = 0.72
ARXIV_DELAY = 3.0
STOPWORDS = {
    "a", "an", "the", "of", "for", "with", "and", "in", "on", "to", "via", "by", "is", "are",
    "from",
}


# ---------------------------------------------------------------- text helpers

def normalize(text):
    text = text.lower().replace("-", " ")
    text = re.sub(r"[^a-z0-9 ]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def similarity(a, b):
    return difflib.SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def safe_filename(title):
    name = title.replace(":", " -").replace("/", "-")
    name = re.sub(r'[\\*?"<>|]+', "", name)
    name = re.sub(r"\s+", " ", name).strip().rstrip(".")
    return name[:180] + ".pdf"


def toml_string(text):
    return json.dumps(text, ensure_ascii=False)


# ---------------------------------------------------------------- catalog and state

def load_catalog():
    with CATALOG.open("rb") as handle:
        data = tomllib.load(handle)
    return data["problems"], data.get("paper", [])


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {}


def save_state(state):
    STATE.write_text(json.dumps(state, indent=1, ensure_ascii=False, sort_keys=True) + "\n")


def entry_key(entry):
    return normalize(entry["title"])


def append_to_catalog(title, problem, why):
    block = "\n[[paper]]\nproblem = " + toml_string(problem) + "\ntitle = " + toml_string(title)
    block += "\nwhy = " + toml_string(why) + "\n"
    with CATALOG.open("a") as handle:
        handle.write(block)


# ---------------------------------------------------------------- network

def http_get(url, timeout=60):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def arxiv_query_for(title):
    words = normalize(title).split()
    terms = []
    for word in words:
        if word not in STOPWORDS and len(terms) < 8:
            terms.append("ti:" + word)
    return " AND ".join(terms)


def search_arxiv(title, limit=5):
    params = urllib.parse.urlencode({"search_query": arxiv_query_for(title), "max_results": limit})
    time.sleep(ARXIV_DELAY)
    feed = ET.fromstring(http_get(ARXIV_API + "?" + params))
    results = []
    for node in feed.findall(ATOM + "entry"):
        found_title = re.sub(r"\s+", " ", node.findtext(ATOM + "title", "")).strip()
        arxiv_id = node.findtext(ATOM + "id", "").rsplit("/abs/", 1)[-1]
        arxiv_id = re.sub(r"v\d+$", "", arxiv_id)
        results.append({
            "title": found_title,
            "year": node.findtext(ATOM + "published", "")[:4],
            "arxiv": arxiv_id,
            "page": "https://arxiv.org/abs/" + arxiv_id,
            "pdf_url": "https://arxiv.org/pdf/" + arxiv_id,
            "source": "arxiv",
        })
    return results


def openalex_pdf(work):
    best = work.get("best_oa_location") or {}
    if best.get("pdf_url"):
        return best["pdf_url"]
    for location in work.get("locations") or []:
        if location.get("pdf_url"):
            return location["pdf_url"]
    return (work.get("open_access") or {}).get("oa_url") or ""


def search_openalex(title, limit=5):
    params = urllib.parse.urlencode({"search": title, "per-page": limit})
    data = json.loads(http_get(OPENALEX_API + "?" + params))
    results = []
    for work in data.get("results", []):
        doi = work.get("doi") or ""
        results.append({
            "title": work.get("title") or "",
            "year": str(work.get("publication_year") or ""),
            "doi": doi,
            "page": doi or work.get("id", ""),
            "pdf_url": openalex_pdf(work),
            "source": "openalex",
        })
    return results


def best_match(title, candidates):
    best = None
    best_score = 0.0
    for candidate in candidates:
        score = similarity(title, candidate["title"])
        if score > best_score:
            best = candidate
            best_score = score
    if best_score >= MATCH_TITLE:
        return best
    return None


def resolve(title):
    try:
        found = best_match(title, search_arxiv(title))
    except Exception as error:  # network or parse error: try the next source
        print("  arXiv error:", error)
        found = None
    if found:
        return found
    try:
        return best_match(title, search_openalex(title))
    except Exception as error:
        print("  OpenAlex error:", error)
        return None


# ---------------------------------------------------------------- download

def is_pdf(data):
    return data[:5] == b"%PDF-"


def download_direct(url, target):
    try:
        data = http_get(url, timeout=120)
    except Exception as error:
        print("  direct download failed:", error)
        return False
    if not is_pdf(data):
        print("  direct download is not a PDF (paywall or landing page)")
        return False
    target.write_bytes(data)
    return True


def pdf_links_on_page(page):
    links = []
    for anchor in page.query_selector_all("a[href]"):
        href = anchor.get_attribute("href") or ""
        text = (anchor.inner_text() or "").strip().lower()
        if ".pdf" in href.lower() or text in ("pdf", "download pdf", "view pdf", "full text pdf"):
            links.append(urllib.parse.urljoin(page.url, href))
    return links


def fetch_pdf_with_context(context, url):
    response = context.request.get(url, timeout=120000)
    body = response.body()
    if is_pdf(body):
        return body
    return None


def browser_try_url(context, url):
    body = fetch_pdf_with_context(context, url)
    if body:
        return body
    page = context.new_page()
    try:
        page.goto(url, timeout=60000, wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        for link in pdf_links_on_page(page)[:5]:
            body = fetch_pdf_with_context(context, link)
            if body:
                return body
    finally:
        page.close()
    return None


def open_browser_context(playwright, headless):
    BROWSER_PROFILE.mkdir(parents=True, exist_ok=True)
    return playwright.chromium.launch_persistent_context(
        str(BROWSER_PROFILE), headless=headless, accept_downloads=True, user_agent=None)


def download_with_browser(jobs):
    """jobs: list of (urls, target). Headless, one browser for the whole batch."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not installed: run through infra/scripts/papers (esteira venv).")
        return 0
    saved = 0
    with sync_playwright() as playwright:
        context = open_browser_context(playwright, headless=True)
        for urls, target in jobs:
            print("browser:", target.name)
            for url in urls:
                try:
                    body = browser_try_url(context, url)
                except Exception as error:
                    print("  browser error:", error)
                    body = None
                if body:
                    target.write_bytes(body)
                    saved += 1
                    break
        context.close()
    return saved


# ---------------------------------------------------------------- filing

def stray_pdfs():
    found = []
    for folder in LEGACY_DIRS:
        if folder.is_dir():
            for path in sorted(folder.glob("*.pdf")):
                found.append(path)
    return found


def match_stray(path, entries, state):
    best = None
    best_score = 0.0
    for entry in entries:
        names = [entry["title"]]
        known = state.get(entry_key(entry), {})
        if known.get("title"):
            names.append(known["title"])
        for name in names:
            score = similarity(path.stem, name)
            if score > best_score:
                best = entry
                best_score = score
    if best_score >= MATCH_FILE:
        return best
    return None


def target_path(entry, info):
    title = info.get("title") or entry["title"]
    return ROOT / entry["problem"] / safe_filename(title)


def file_strays(entries, state):
    for path in stray_pdfs():
        entry = match_stray(path, entries, state)
        if entry is None:
            UNSORTED.mkdir(exist_ok=True)
            shutil.move(str(path), str(UNSORTED / path.name))
            print("unsorted:", path.name)
            continue
        info = state.setdefault(entry_key(entry), {})
        target = target_path(entry, info)
        if target.exists():
            print("duplicate kept in unsorted:", path.name)
            UNSORTED.mkdir(exist_ok=True)
            shutil.move(str(path), str(UNSORTED / path.name))
            continue
        target.parent.mkdir(exist_ok=True)
        shutil.move(str(path), str(target))
        info["file"] = str(target.relative_to(ROOT))
        print("filed:", path.name, "->", info["file"])


def rename_to_canonical(entry, info):
    target = target_path(entry, info)
    current = ROOT / info["file"] if info.get("file") else None
    if current and current.exists() and current != target and not target.exists():
        target.parent.mkdir(exist_ok=True)
        current.rename(target)
    if target.exists():
        info["file"] = str(target.relative_to(ROOT))
        return True
    return False


def candidate_urls(info):
    urls = []
    for key in ("pdf_url", "page"):
        if info.get(key) and info[key] not in urls:
            urls.append(info[key])
    if info.get("doi") and info["doi"] not in urls:
        urls.append(info["doi"])
    return urls


# ---------------------------------------------------------------- README generation

def paper_link(entry, info):
    title = info.get("title") or entry["title"]
    if info.get("page"):
        return "[" + title + "](" + info["page"] + ")"
    return title


def pdf_cell(info):
    if info.get("file") and (ROOT / info["file"]).exists():
        name = Path(info["file"]).name
        return "[PDF](" + urllib.parse.quote(name) + ")"
    return "missing"


def papers_of(problem_id, entries):
    selected = []
    for entry in entries:
        if entry["problem"] == problem_id:
            selected.append(entry)
    return selected


def count_downloaded(selected, state):
    count = 0
    for entry in selected:
        info = state.get(entry_key(entry), {})
        if info.get("file") and (ROOT / info["file"]).exists():
            count += 1
    return count


def write_problem_readme(problem_id, problem, entries, state):
    lines = ["# " + problem["title"], ""]
    lines.append("Stage: **" + problem["stage"] + "** · Status: **" + problem["status"] + "**")
    lines += ["", "**Today:** " + problem["today"], "", "**Gap:** " + problem["gap"], ""]
    lines += ["| Paper | Year | Why it matters | File |", "|---|---|---|---|"]
    for entry in papers_of(problem_id, entries):
        info = state.get(entry_key(entry), {})
        why = entry.get("why", "").replace("|", "/")
        cells = [paper_link(entry, info), info.get("year", ""), why, pdf_cell(info)]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "Generated by `infra/scripts/papers sync` from `../catalog.toml`.", ""]
    folder = ROOT / problem_id
    folder.mkdir(exist_ok=True)
    (folder / "README.md").write_text("\n".join(lines))


def sorted_problems(problems):
    items = list(problems.items())
    items.sort(key=lambda item: item[1]["order"])
    return items


def write_index(problems, entries, state):
    lines = ["# Research library", ""]
    lines.append("Papers grouped by the problem they solve, in pipeline order. PDFs are not "
                 "versioned (copyright); the catalog and these indexes are.")
    lines += ["", "- Add a paper: `infra/scripts/papers add \"Title\" --problem <id> --why \"..\"`",
              "- Download everything missing: `infra/scripts/papers sync`",
              "- Sign in once for paywalled sources: `infra/scripts/papers login https://...`", ""]
    lines += ["| # | Stage | Problem | Status | PDFs |", "|---|---|---|---|---|"]
    for problem_id, problem in sorted_problems(problems):
        selected = papers_of(problem_id, entries)
        done = str(count_downloaded(selected, state)) + "/" + str(len(selected))
        link = "[" + problem["title"] + "](" + problem_id + "/README.md)"
        cells = [str(problem["order"]), problem["stage"], link, problem["status"], done]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## Gaps", ""]
    for problem_id, problem in sorted_problems(problems):
        lines.append("- **" + problem_id + "**: " + problem["gap"])
    lines.append("")
    (ROOT / "README.md").write_text("\n".join(lines))


# ---------------------------------------------------------------- commands

def resolve_entries(entries, state):
    for entry in entries:
        info = state.setdefault(entry_key(entry), {})
        if info.get("resolved"):
            continue
        print("resolve:", entry["title"])
        found = resolve(entry["title"])
        if found:
            info.update(found)
            info["resolved"] = True
        else:
            print("  not found in arXiv/OpenAlex")
        save_state(state)


def download_missing(entries, state, use_browser):
    browser_jobs = []
    for entry in entries:
        info = state.setdefault(entry_key(entry), {})
        if rename_to_canonical(entry, info):
            continue
        target = target_path(entry, info)
        target.parent.mkdir(exist_ok=True)
        print("download:", target.name)
        if info.get("pdf_url") and download_direct(info["pdf_url"], target):
            info["file"] = str(target.relative_to(ROOT))
            continue
        urls = candidate_urls(info)
        if urls:
            browser_jobs.append((urls, target))
    save_state(state)
    if use_browser and browser_jobs:
        download_with_browser(browser_jobs)
        for entry in entries:
            rename_to_canonical(entry, state.setdefault(entry_key(entry), {}))
        save_state(state)


def selected_entries(entries, problem):
    if not problem:
        return entries
    return papers_of(problem, entries)


def command_sync(args):
    problems, entries = load_catalog()
    state = load_state()
    work = selected_entries(entries, args.problem)
    resolve_entries(work, state)
    file_strays(entries, state)
    download_missing(work, state, not args.no_browser)
    for problem_id, problem in problems.items():
        write_problem_readme(problem_id, problem, entries, state)
    write_index(problems, entries, state)
    save_state(state)
    command_status(args)


def command_add(args):
    problems, entries = load_catalog()
    if args.problem not in problems:
        sys.exit("unknown problem; choose one of: " + ", ".join(problems))
    for entry in entries:
        if similarity(entry["title"], args.title) >= MATCH_TITLE:
            sys.exit("already in the catalog: " + entry["title"])
    append_to_catalog(args.title, args.problem, args.why)
    args.no_browser = False
    command_sync(args)


def command_find(args):
    candidates = search_arxiv(args.query, limit=10) + search_openalex(args.query, limit=10)
    for candidate in candidates:
        print(candidate["year"], candidate["source"], "|", candidate["title"])
        print("   ", candidate["page"])


def command_status(args):
    problems, entries = load_catalog()
    state = load_state()
    total = 0
    for problem_id, _problem in sorted_problems(problems):
        selected = papers_of(problem_id, entries)
        done = count_downloaded(selected, state)
        total += done
        print(problem_id.ljust(24), str(done) + "/" + str(len(selected)))
        for entry in selected:
            info = state.get(entry_key(entry), {})
            if not (info.get("file") and (ROOT / info["file"]).exists()):
                print("   missing:", entry["title"])
    print("total downloaded:", total, "of", len(entries))


def command_login(args):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = open_browser_context(playwright, headless=False)
        page = context.new_page()
        page.goto(args.url)
        print("Sign in, then close the browser window.")
        page.wait_for_event("close", timeout=0)
        context.close()


# ---------------------------------------------------------------- app library (shelf.toml)

def load_shelf():
    with SHELF.open("rb") as handle:
        return tomllib.load(handle)


def shelf_folder(entry, shelf):
    """Folder of the paper in the app library: the first `[[shelf]]` title prefix that matches,
    else the folder of its catalog problem."""
    title = normalize(entry["title"])
    for group in shelf.get("shelf", []):
        for prefix in group["papers"]:
            key = normalize(prefix)
            if title == key or title.startswith(key + " "):
                return shelf["root"] + "/" + group["folder"]
    return shelf["root"] + "/" + shelf["problems"][entry["problem"]]


def env_value(path, name):
    if not path.is_file():
        return ""
    for line in path.read_text().splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip()
    return ""


def library_credentials():
    """SOLUMIA_URL and SOLUMIA_TOKEN, or the gateway of the worker and the first full-scope
    client key of the backend .env of this PC."""
    platform = ROOT.parent.parent / "plataforma"
    url = os.environ.get("SOLUMIA_URL", "")
    if not url:
        gateway = env_value(platform / "worker" / ".env", "WORKER_GATEWAY_URL")
        parts = urllib.parse.urlsplit(gateway)
        scheme = "https" if parts.scheme == "wss" else "http"
        url = scheme + "://" + parts.netloc
    token = os.environ.get("SOLUMIA_TOKEN", "")
    if not token:
        keys = env_value(platform / "backend" / ".env", "GATEWAY_CLIENT_API_KEYS")
        for key in keys.split(","):
            key = key.strip()
            if key and ":" not in key:
                token = key
                break
    return url.rstrip("/"), token


def api_request(url, token, method="GET", body=None, content_type="application/json"):
    headers = {"Authorization": "Bearer " + token, "User-Agent": USER_AGENT}
    if body is not None:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read())


def upload_pdf(base, token, path, folder):
    boundary = "----papers" + os.urandom(8).hex()
    name = path.name.replace('"', "")
    parts = [
        "--" + boundary + '\r\nContent-Disposition: form-data; name="pasta"\r\n\r\n'
        + folder + "\r\n",
        "--" + boundary + '\r\nContent-Disposition: form-data; name="arquivo"; filename="' + name
        + '"\r\nContent-Type: application/pdf\r\n\r\n',
    ]
    body = "".join(parts).encode() + path.read_bytes() + ("\r\n--" + boundary + "--\r\n").encode()
    return api_request(base + "/api/arquivos", token, "POST", body,
                       "multipart/form-data; boundary=" + boundary)


def library_fields(entry, info, folder, problems, meta):
    tags = list(meta.get("tags") or [])
    for tag in ("artigo científico", entry["problem"]):
        if tag not in tags:
            tags.append(tag)
    summary = "Problema: " + problems[entry["problem"]]["title"] + "."
    if entry.get("why"):
        summary += "\n" + entry["why"]
    fields = {"titulo": entry["title"][:200], "pasta": folder, "tags": tags, "material": "artigo",
              "area": folder.rsplit("/", 1)[-1][:80], "resumo": summary[:2000]}
    year = str(info.get("year") or "")
    if year.isdigit():
        fields["ano"] = int(year)
    return fields


def command_library(args):
    problems, entries = load_catalog()
    state = load_state()
    shelf = load_shelf()
    base, token = library_credentials()
    if not args.dry_run and (not base or not token):
        sys.exit("set SOLUMIA_URL and SOLUMIA_TOKEN (Bearer token of the app)")
    sent = 0
    for entry in selected_entries(entries, args.problem):
        info = state.get(entry_key(entry), {})
        path = ROOT / info["file"] if info.get("file") else None
        if path is None or not path.is_file():
            continue
        folder = shelf_folder(entry, shelf)
        if args.dry_run:
            print(folder, "|", entry["title"])
            continue
        try:
            meta = upload_pdf(base, token, path, folder)
            fields = library_fields(entry, info, folder, problems, meta)
            api_request(base + "/api/arquivos/" + meta["id"], token, "PATCH",
                        json.dumps(fields).encode())
        except urllib.error.HTTPError as error:
            sys.exit(f"{error.code} on {entry['title']}: {error.read()[:300]!r}")
        sent += 1
        action = "updated: " if meta.get("duplicado") else "added: "
        print(action + folder + " | " + entry["title"])
    if not args.dry_run:
        print(f"{sent} papers in the library")


def build_parser():
    parser = argparse.ArgumentParser(description="Research library manager")
    commands = parser.add_subparsers(dest="command", required=True)
    sync = commands.add_parser("sync")
    sync.add_argument("--problem")
    sync.add_argument("--no-browser", action="store_true")
    add = commands.add_parser("add")
    add.add_argument("title")
    add.add_argument("--problem", required=True)
    add.add_argument("--why", default="")
    find = commands.add_parser("find")
    find.add_argument("query")
    commands.add_parser("status")
    login = commands.add_parser("login")
    login.add_argument("url", nargs="?", default="https://scholar.google.com")
    library = commands.add_parser("library")
    library.add_argument("--problem")
    library.add_argument("--dry-run", action="store_true")
    return parser


def main():
    args = build_parser().parse_args()
    handlers = {"sync": command_sync, "add": command_add, "find": command_find,
                "status": command_status, "login": command_login,
                "library": command_library}
    handlers[args.command](args)


if __name__ == "__main__":
    main()
