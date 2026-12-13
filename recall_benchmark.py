"""Independent retrieval smoke set. Kept out of persistent memory."""
from recall import Index

CASES = [
    ("The bakery closes at sunset.", "How late can I buy bread?"),
    ("The library opens at nine every morning.", "When can I borrow books?"),
    ("The mechanic replaced the worn brake pads.", "Who fixed my car's stopping system?"),
    ("The bicycle has a punctured rear tire.", "Why is the back wheel on my bike flat?"),
    ("The hotel reservation includes breakfast.", "Does my lodging cover the morning meal?"),
    ("The airline permits one carry-on bag.", "How much luggage may I bring aboard the flight?"),
    ("The gardener planted roses near the entrance.", "Where are the flowers growing?"),
    ("The plumber repaired the kitchen faucet.", "Who stopped the dripping tap?"),
    ("The refrigerator is empty except for cheese.", "What food remains in the fridge?"),
    ("The puppy is afraid of thunder.", "Why does my dog hide during storms?"),
    ("The school cancelled classes because of snow.", "Why are students staying home in winter weather?"),
    ("The concert tickets are sold out.", "Can I still get seats for the music show?"),
]
NEGATIVES = ["What is the capital of Peru?", "Explain quantum entanglement.",
             "Which programming language compiles this project?", "How many moons orbit Jupiter?"]


def evaluate(encoder):
    docs=[dict(relative_path=f"sample-{i}",content=text) for i,(text,_) in enumerate(CASES)]
    report={}
    for name,model in (("lexical",None),("hybrid",encoder)):
        index=Index(docs,model)
        hits=[text in index.search(query).split("\n\n")[0] for text,query in CASES]
        report[name]=dict(top_one=sum(hits),total=len(hits),misses=[i for i,v in enumerate(hits) if not v],
                          unrelated_returns=sum(bool(index.search(q)) for q in NEGATIVES),unrelated=len(NEGATIVES))
    return report
