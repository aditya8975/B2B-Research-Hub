.PHONY: install demo app test export clean
install:
	pip install -r requirements-dev.txt
demo:
	python cli.py seed --reset
app:
	streamlit run app.py
test:
	python -m pytest -q
export:
	python cli.py export --csv
clean:
	rm -f data/research.db
