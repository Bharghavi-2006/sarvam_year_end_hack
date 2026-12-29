"""Retrieval quality on a small gold set: does the right section reach the model, and how high up?
Run: python eval_retrieval.py   (local data and embeddings only, no Sarvam calls)."""
import sys

from app import pipelines as p

# (question, title prefix of the section that must be retrieved)
GOLD = [
    ("Is it an offence to deliberately insult another community's religion?", "BNS 2023 s.299:"),
    ("so what can I do if someone insults my religion", "BNSS 2023 s.173:"),
    ("Where should I go and report it if someone hurts my religious sentiments?", "BNSS 2023 s.173:"),
    ("How do I file an FIR at a police station?", "BNSS 2023 s.173:"),
    ("What is the punishment for public nuisance?", "BNS 2023 s.292:"),
    ("Can I defecate on a bus seat?", "BNS 2023 s.270:"),
    ("What is the punishment for theft?", "BNS 2023 s.303:"),
    ("Do I have freedom of speech and expression?", "Constitution art.19:"),
    ("Within how many days must a buyer pay a micro supplier?", "MSMED Act 2006 s.15:"),
    ("Drunk person causing a nuisance in a train", "Railways Act 1989 s.145:"),
    ("Penalty for travelling in a bus without a ticket", "Motor Vehicles Act 1988 s.178:"),
    ("What happens when an agent does more than they are authorised to do?", "Indian Contract Act 1872 s.227:"),
]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    found, rr, size = 0, 0.0, 0
    for question, want in GOLD:
        titles = [s["title"] for s in p._sources(question, "eval", None, None)]
        rank = next((n for n, t in enumerate(titles, 1) if t.startswith(want)), 0)
        found, rr, size = found + bool(rank), rr + (1 / rank if rank else 0), size + len(titles)
        print(f"{rank or 'MISS':>4}  {want:32} {question}")
    n = len(GOLD)
    print(f"\nrecall {found}/{n}   MRR {rr / n:.2f}   sources sent {size / n:.1f} per question")
