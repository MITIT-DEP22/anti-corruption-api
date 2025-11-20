# ANTI-CORRUPTION API

## Developer notes

### Preparing

```shell
cd scripts

python -m venv .venv

source .venv/bin/activate

pip install -r requirements.txt
```

### Cache structure

```shell
cache
├── clean     # data after txt_clean.py
│   ├── guidelines
│   │   └── ...
│   ├── handbook
│   │   └── ...
│   ├── laws_txt
│   │   └── ...
│   ├── legal_foundations
│   │   └── ...
│   └── risks
│       └── ...
├── laws_txt   # data after laws_parser.py
│   └── ...
├── risks      # data after risk_parser.py
│   └── ...
├── semantic   # data after semantic_chunker.py
│   ├── guidelines
│   │   └── ...
│   ├── handbook
│   │   └── ...
│   ├── laws_txt
│   │   └── ...
│   ├── legal_foundations
│   │   └── ...
│   └── risks
│       └── ...
└── static    # static cache, added manually, GIT versioned
    ├── guidelines
    │   └── ...
    ├── handbook
    │   └── ..
    └── legal_foundations
        └── ...


```

> [!IMPORTANT]
> Perform next steps in their order

### Pull data

To pull laws from zakon.rada.gov.ua fill `laws_list.txt` and fill with laws id on each line, than
use [laws_parser.py](scripts/laws_parser.py) script to pull them into `cache/laws_txt`

Pull `risks` using [risk_parser.py](scripts/risk_parser.py)

### Clean data

```shell
python3 txt_cleaner.py
```

### Perform semantic chunking

```shell
python3 semantic_chunker.py
```

### Fill chromadb

```shell
python3 chroma_fill.py
```

> [!TIP]
> chroma_fill.py use `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` embedding model