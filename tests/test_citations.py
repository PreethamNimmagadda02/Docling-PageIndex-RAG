"""Citation parsing."""
from rag.generate.citations import parse_citations


def test_range_page_and_reordered_attrs():
    a = ("Revenue rose <cite doc=\"AMD_2022_10K\" page=\"41-43\"/>. "
         "Costs fell <cite page='12' block='#/texts/3' doc='BOEING_2022_10K'/>.")
    p = parse_citations(a)
    assert p[0][:3] == ("AMD_2022_10K", 41, None)
    assert p[1][:3] == ("BOEING_2022_10K", 12, "#/texts/3")
