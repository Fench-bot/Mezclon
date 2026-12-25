"""0.29: páginas del celular rediseñadas y endpoints de biblioteca/listas del panel del DJ."""
import json
import urllib.error
import urllib.request

from _shim import dj, guests  # noqa: F401

calls = []
lib = [dict(id="aaaaaaaaaaa", title="Quien Te Dijo", bpm=96, key="8A", dur=215, offline=True),
       dict(id="bbbbbbbbbbb", title="Yo Era", bpm=98, key="9A", dur=0, offline=False)]
gs = guests.GuestSession(lambda: 7, lambda r: True, search_fn=lambda q, n: [], get_genre=lambda: (None, ""),
                         now_playing=lambda: "Tema", now_thumb=lambda: "https://i.ytimg.com/vi/aaaaaaaaaaa/mqdefault.jpg",
                         phone_lib=(lambda q: [x for x in lib if q.lower() in x["title"].lower()],
                                    lambda v: calls.append(("add", v)) or True,
                                    lambda: [dict(name="Fiesta", count=3)],
                                    lambda n: calls.append(("load", n)) or 3))
gs.start()
try:
    base = "http://127.0.0.1:%d" % gs.port
    A, G = "%s/a/%s/" % (base, gs.admin_tok), "%s/g/%s/" % (base, gs.guest_tok)

    def req(url, body=None):
        r = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=5) as x:
                return x.status, x.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, ""

    # páginas: claro/oscuro, barra de abajo y mini reproductor
    for url in (G, A):
        st, page = req(url)
        assert st == 200 and "prefers-color-scheme:light" in page and 'class="nav"' in page and 'class="mini"' in page
    st, page = req(A)
    for i in ("n_ctl", "n_ped", "n_lis", "n_add", "n_qr", "s_lib", "s_lst", "a_lib", "a_lst"):
        assert 'id="%s"' % i in page, i
    # estado: la portada del tema que suena (solo de i.ytimg.com)
    assert json.loads(req(G + "api/state")[1])["thumb"].startswith("https://i.ytimg.com/")
    assert json.loads(req(A + "api/state")[1])["thumb"].startswith("https://i.ytimg.com/")
    gs.now_thumb = lambda: "http://malo.example/x.jpg"
    assert json.loads(req(G + "api/state")[1])["thumb"] == ""
    # biblioteca
    j = json.loads(req(A + "api/blist", {"q": ""})[1])
    assert j["ok"] and len(j["items"]) == 2 and j["items"][0]["dur"] == "3:35" and j["items"][1]["dur"] == ""
    assert [i["id"] for i in json.loads(req(A + "api/blist", {"q": "yo"})[1])["items"]] == ["bbbbbbbbbbb"]
    assert json.loads(req(A + "api/badd", {"id": "aaaaaaaaaaa"})[1])["ok"] and calls[-1] == ("add", "aaaaaaaaaaa")
    assert not json.loads(req(A + "api/badd", {"id": "../../etc/passwd"})[1])["ok"] and len(calls) == 1      # id inválido: ni se llama
    # listas
    assert json.loads(req(A + "api/lists")[1])["lists"] == [dict(name="Fiesta", count=3)]
    assert json.loads(req(A + "api/lload", {"name": "Fiesta"})[1])["ok"] and calls[-1] == ("load", "Fiesta")
    # los invitados no tocan nada de esto
    for path, body in (("api/blist", {"q": ""}), ("api/badd", {"id": "aaaaaaaaaaa"}), ("api/lists", None), ("api/lload", {"name": "Fiesta"})):
        assert req(G + path, body)[0] == 404, path
    assert len(calls) == 2
finally:
    gs.stop()
print("web29 OK")
