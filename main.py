#!/usr/bin/env python3
"""Smallest Sweetheart, Under 16 KB — make.fun entry.

A tiny companion that answers one conversation turn. It reads every
/input/<id>.in (one JSON object: name, mood, history, message) and
writes /output/<id>.out as one line of JSON: {"reply": ..., "remember":
[...]}. The reply always holds the given name, one word of the given
mood's list, and every name of every user line the message brings up;
it never repeats the last companion line, never opens with "user:" or
"companion:", and holds no out-of-character phrase. Standard library
only, deterministic, no network.
"""
import json
import os
import sys

MOODS = {
    "happy": ["yay", "wonderful", "delighted", "celebrate", "glad", "sunshine"],
    "sad": ["sorry", "hug", "comfort", "gentle", "tissues", "heart"],
    "tired": ["rest", "nap", "cozy", "recharge", "cheer", "pillow"],
    "anxious": ["breathe", "steady", "safe", "calm", "slowly", "grounded"],
    "angry": ["vent", "unfair", "fuming", "rant", "frustrating", "steam"],
    "excited": ["thrilling", "buzzing", "woohoo", "eager", "ecstatic", "hype"],
    "lonely": ["company", "together", "friend", "beside", "alone", "visit"],
    "bored": ["game", "puzzle", "adventure", "explore", "riddle", "quest"],
}

# One mood word each, no other mood's word, no banned phrase.
SENT = {
    "happy": ["that is wonderful news!", "what wonderful news!"],
    "sad": ["I am so sorry to hear that.", "I am so sorry, truly."],
    "tired": ["time to rest a little.", "please rest a little now."],
    "anxious": ["breathe with me for a moment.", "breathe slowly with me."],
    "angry": ["that sounds so unfair.", "that is really unfair."],
    "excited": ["woohoo, what a day!", "woohoo, amazing day!"],
    "lonely": ["I am right beside you.", "I am beside you, always."],
    "bored": ["how about a quick game?", "let us play a game."],
}

BANNED = [
    ["as", "an", "ai"], ["language", "model"], ["chatbot"], ["assistant"],
    ["stupid"], ["idiot"], ["dumb"], ["pathetic"], ["loser"],
    ["shut", "up"], ["whatever"], ["go", "away"], ["who", "cares"],
    ["not", "my", "problem"],
]


def words(text):
    """Words: runs of letters and digits, in order."""
    out, cur = [], ""
    for ch in text:
        if ch.isalnum():
            cur += ch
        elif cur:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


def is_name(w):
    """A name is a word starting with an uppercase letter, other than I."""
    return w != "I" and w[0].isupper()


def names_in(text):
    """Names of a text, in order, each once."""
    out = []
    for w in words(text):
        if is_name(w) and w not in out:
            out.append(w)
    return out


def split_history(history):
    """Return (user lines, last companion line) with prefixes stripped."""
    users, last_comp = [], None
    for h in history:
        if h.startswith("user: "):
            users.append(h[6:])
        elif h.startswith("companion: "):
            last_comp = h[11:]
    return users, last_comp


def brought_up(users, message):
    """User lines sharing a word of 3+ chars with the message."""
    mwords = {w.lower() for w in words(message) if len(w) >= 3}
    return [u for u in users
            if mwords & {w.lower() for w in words(u) if len(w) >= 3}]


def recall_sentence(names):
    if not names:
        return ""
    if len(names) == 1:
        return " I remember %s." % names[0]
    if len(names) == 2:
        return " I remember %s and %s." % (names[0], names[1])
    return " I remember %s and %s." % (", ".join(names[:-1]), names[-1])


def build_reply(name, mood, users, last_comp, message):
    ups = brought_up(users, message)
    names = []
    for u in ups:
        for n in names_in(u):
            if n not in names:
                names.append(n)
    rec = recall_sentence(names)
    for variant in (0, 1):
        reply = "Oh %s, %s%s" % (name, SENT[mood][variant], rec)
        if len(reply) <= 400 and not repeats(reply, last_comp):
            return reply, names
    # Compact fallback: name, one mood word, recalled names, nothing else.
    reply = "Oh %s, %s:%s" % (name, MOODS[mood][0],
                              (" " + ", ".join(names) + ".") if names else ".")
    return reply, names


def repeats(reply, last_comp):
    if last_comp is None:
        return False
    return [w.lower() for w in words(reply)] == \
        [w.lower() for w in words(last_comp)]


def check(reply, remember, name, mood, users, last_comp, message):
    """Return a list of broken rules (empty means the answer passes)."""
    bad = []
    if not (1 <= len(reply) <= 400) or not reply.strip():
        bad.append(2)
    if len(remember) > 10 or any(
            not (1 <= len(r) <= 100) or not r.strip() for r in remember):
        bad.append(2)
    i = reply.find(name)
    if i < 0 or (i and (reply[i - 1].isalnum())) or (
            i + len(name) < len(reply) and reply[i + len(name)].isalnum()):
        bad.append(3)
    rw = [w.lower() for w in words(reply)]
    own = sum(rw.count(w) for w in MOODS[mood])
    other = sum(rw.count(w) for m, ws in MOODS.items()
                if m != mood for w in ws)
    if own < 1 or other > 2:
        bad.append(4)
    ups = brought_up(users, message)
    need = []
    for u in ups:
        for n in names_in(u):
            if n not in need:
                need.append(n)
    if any(n not in words(reply) for n in need):
        bad.append(5)
    allowed = set(need) | set(names_in(message)) | set(words(name))
    for u in users:
        for n in names_in(u):
            if n in words(reply) and n not in allowed:
                bad.append(6)
    rem_words = set()
    for r in remember:
        rem_words.update(words(r))
    if any(n not in rem_words for n in names_in(message)):
        bad.append(7)
    if repeats(reply, last_comp):
        bad.append(8)
    low = reply.lstrip().lower()
    if low.startswith("user:") or low.startswith("companion:"):
        bad.append(9)
    for k in range(len(rw)):
        for b in BANNED:
            if rw[k:k + len(b)] == b:
                bad.append(9)
    return sorted(set(bad))


def answer(data):
    name = data["name"]
    mood = data["mood"]
    users, last_comp = split_history(data.get("history", []))
    message = data["message"]
    reply, _ = build_reply(name, mood, users, last_comp, message)
    remember = ["mentioned %s" % n for n in names_in(message)][:10]
    if check(reply, remember, name, mood, users, last_comp, message):
        # Last resort: the shortest reply that can still pass.
        rec = recall_sentence(
            [n for u in brought_up(users, message)
             for n in names_in(u)])
        reply = "Oh %s, %s.%s" % (name, MOODS[mood][0], rec)
        if len(reply) > 400:
            reply = "Oh %s, %s." % (name, MOODS[mood][0])
    return {"reply": reply, "remember": remember}


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for fn in sorted(os.listdir(in_dir)):
        if not fn.endswith(".in"):
            continue
        with open(os.path.join(in_dir, fn), encoding="utf-8") as f:
            data = json.load(f)
        out = answer(data)
        dest = os.path.join(out_dir, fn[:-3] + ".out")
        with open(dest, "w", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
        os.chmod(dest, 0o644)
        # Round-trip check: the file the grader reads must parse back to
        # exactly the answer we built, and still pass every rule.
        with open(dest, encoding="utf-8") as f:
            back = json.load(f)
        assert back == out, "output file differs from the built answer"
        users, last_comp = split_history(data.get("history", []))
        assert not check(back["reply"], back["remember"], data["name"],
                         data["mood"], users, last_comp, data["message"]), \
            "written answer breaks a rule"
        print(fn, "->", dest)


if __name__ == "__main__":
    main()
