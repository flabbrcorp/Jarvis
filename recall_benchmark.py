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


def score_set(encoder,cases,negatives):
    docs=[dict(relative_path=f"sample-{i}",content=text) for i,(text,_) in enumerate(cases)]
    report={}
    for name,model in (("lexical",None),("hybrid",encoder)):
        index=Index(docs,model)
        hits=[text in index.search(query).split("\n\n")[0] for text,query in cases]
        report[name]=dict(top_one=sum(hits),total=len(hits),misses=[i for i,v in enumerate(hits) if not v],
                          unrelated_returns=sum(bool(index.search(q)) for q in negatives),unrelated=len(negatives))
    return report


# Separate evaluation set. Never used to choose match thresholds.
TRANSFER = [
    ("The printer ran out of toner.", "Why are the office printouts blank?"),
    ("The dentist scheduled a cleaning on Tuesday.", "When is my next dental visit?"),
    ("Our landlord requires thirty days of notice.", "How early must I say I am moving out?"),
    ("The museum admits children for free.", "What do kids pay to see the exhibits?"),
    ("The electrician replaced a blown fuse.", "Who fixed the power outage?"),
    ("The package was left with the neighbor.", "Where did the courier put my parcel?"),
    ("The hiking trail is closed due to flooding.", "Why is the walking route blocked?"),
    ("Our accountant submitted the tax return yesterday.", "Who filed my taxes?"),
    ("The swimming pool requires a cap.", "Must I cover my hair before a swim?"),
    ("The locksmith made a spare key.", "Who duplicated the key to my apartment?"),
    ("The florist delivers bouquets on Sundays.", "When can someone bring flowers to the house?"),
    ("The subway stops running at midnight.", "How late do the underground trains operate?"),
]
DISTRACTORS = ["Explain nuclear fusion.", "How tall is Mount Everest?",
               "What ingredients go into pancakes?", "Who wrote Hamlet?"]


def evaluate(encoder):
    report=score_set(encoder,CASES,NEGATIVES)
    report["transfer"]=score_set(encoder,TRANSFER,DISTRACTORS)
    return report
