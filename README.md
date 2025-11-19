# ANTI-CORRUPTION API

## Dev notes

### Scripts usage:
```shell
cd scripts

python -m venv .venv

source .venv/bin/activate

pip install -r requirements.txt
```

type:

handbook
regulation
risk
law

### Pull laws

To pull laws from zakon.rada.gov.ua create `laws_list.txt` and fill with laws id on each line, than
use [download_laws.py](scripts/laws_parser.py) script to pull them into `cache/laws_txt`