from harnesshorizonproject import store
from harnesshorizonproject.freeze import find_functions, freeze

SOURCE = '''
def greet(name):
    return f"Hello, {name}"


class Store:
    def save(self, item):
        return item
'''


def test_finds_functions_and_methods():
    assert set(find_functions(SOURCE)) == {"greet", "Store.save"}


def test_formatting_and_comments_do_not_change_the_fingerprint():
    reformatted = '''
# a comment
def greet( name ):

    return f"Hello, {name}"   # another comment


class Store:
    def save(self,item):
        return item
'''
    before, after = find_functions(SOURCE), find_functions(reformatted)
    assert before["greet"].hash == after["greet"].hash
    assert before["Store.save"].hash == after["Store.save"].hash


def test_changing_the_body_changes_the_fingerprint():
    edited = SOURCE.replace('f"Hello, {name}"', 'f"Hi, {name}"')
    assert find_functions(SOURCE)["greet"].hash != find_functions(edited)["greet"].hash


def test_freeze_saves_every_function(tmp_path):
    (tmp_path / "app.py").write_text(SOURCE)
    freeze(tmp_path, [tmp_path / "app.py"])

    data = store.load(tmp_path)
    assert set(data["files"]["app.py"]) == {"greet", "Store.save"}
    assert "frozen_at" in data


def test_freeze_a_folder_skips_hidden_and_venv(tmp_path):
    (tmp_path / "app.py").write_text(SOURCE)
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "lib.py").write_text(SOURCE)
    freeze(tmp_path, [tmp_path])

    assert list(store.load(tmp_path)["files"]) == ["app.py"]
