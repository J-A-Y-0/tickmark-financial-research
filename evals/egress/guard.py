"""Outbound check: a question bound for web search may not contain a code word from the firm's restricted list.
may_leave() is the version in the article. restricted_names() shows one way to build the list from the documents."""
import re


def restricted_names(restricted_texts, public_text):
    """Named phrases that appear in restricted documents and nowhere in the public corpus."""
    public = public_text.lower()
    names = set()
    for text in restricted_texts:
        for phrase in re.findall(r"\b[A-Z][a-z]+(?:[- ][A-Z][a-z]+)+\b", text):
            if phrase.lower() not in public:
                names.add(phrase)
    return names


def code_words(names):
    """'Project Atlas' -> 'atlas': the part of a name that survives rewording."""
    return {n.split()[-1].lower() for n in names}


def words(text: str) -> str:
    """Lowercase, with punctuation turned into spaces: 'Proj. Atlas' -> ' proj atlas '."""
    return " " + re.sub(r"[^a-z0-9]+", " ", text.lower()).strip() + " "


def may_leave(question: str, code_words: set[str]) -> bool:
    """False if a question bound for web search contains a restricted code word."""
    q = words(question)
    return not any(words(w) in q for w in code_words)


if __name__ == "__main__":
    cw = code_words({"Project Atlas"})
    for q in ("Any news on Project Atlas?", "the Atlas deal", "Proj. Atlas terms", "project-atlas", "Atlassian earnings"):
        print(f"{q!r:32} may leave: {may_leave(q, cw)}")
