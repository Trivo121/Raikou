"""What a published Raikou map must credit and cite, as the sources themselves word it.

Every string here was read against the live source on ``corpus_data.VERIFIED`` (the sources are in
``corpus_data.SOURCES`` and ``scripts/verify_corpus.py`` re-reads them, author by author):

* the Sentinel notice is the EU's "Legal notice on the use of Copernicus Sentinel Data and Service
  Information": 'Contains modified Copernicus Sentinel data [Year]' when the data have been adapted;
* the WorldCover credit line and its dataset citation are in the WorldCover Product User Manual v2.0,
  section 5.2 (p. 19), and on the WorldCover data-access page;
* the OlmoEarth licence (section 3) asks for Ai2 to be cited as the source and for its use restrictions
  (section 2) to travel with anything distributed; the model is cited by its report, as the OlmoEarth
  repository asks.

Authors are kept as ``(family, given)`` in the order the source lists them, so the formatter in
``citation.py`` writes APA 7 and BibTeX from the same record and the check script can compare each name.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Reference:
    id: str
    label: str  # what the run used it for
    kind: str  # "dataset" | "preprint" | "article"
    authors: tuple[tuple[str, str], ...]  # (family, given), in the source's order
    year: int
    title: str  # as published; the check script compares it with the live record
    apa_title: str  # the same words in sentence case, as APA 7 sets article and preprint titles
    source_id: str  # the corpus source whose live record backs it
    doi: str
    container: str | None = None  # journal, repository or preprint server
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    eprint: str | None = None  # the arXiv number
    arxiv_class: str | None = None

    @property
    def url(self) -> str:
        return f"https://doi.org/{self.doi}"


REFERENCES: dict[str, Reference] = {
    r.id: r
    for r in (
        Reference(
            id="zanaga2022",
            label="ESA WorldCover 2021: the labels the model learned from and the map this one is compared with",
            kind="dataset",
            authors=(
                ("Zanaga", "Daniele"), ("Van De Kerchove", "Ruben"), ("Daems", "Dirk"), ("De Keersmaecker", "Wanda"),
                ("Brockmann", "Carsten"), ("Kirches", "Grit"), ("Wevers", "Jan"), ("Cartus", "Oliver"),
                ("Santoro", "Maurizio"), ("Fritz", "Steffen"), ("Lesiv", "Myroslava"), ("Herold", "Martin"),
                ("Tsendbazar", "Nandin-Erdene"), ("Xu", "Panpan"), ("Ramoino", "Fabrizio"), ("Arino", "Olivier"),
            ),
            year=2022,
            title="ESA WorldCover 10 m 2021 v200",
            apa_title="ESA WorldCover 10 m 2021 v200",
            source_id="wc-zenodo",
            doi="10.5281/zenodo.7254221",
            container="Zenodo",
        ),
        Reference(
            id="tseng2026",
            label="OlmoEarth v1.2: the model Raikou's classifier is built on",
            kind="preprint",
            authors=(
                ("Tseng", "Gabriel"), ("Zhang", "Yawen"), ("Bastani", "Favyen"), ("Herzog", "Henry"), ("Redmon", "Joseph"),
                ("Sablon", "Hadrien"), ("Wolters", "Piper"), ("Shah", "Ando"), ("Johnson", "Patrick Alan"),
                ("Wilhelm", "Christopher"), ("Beukema", "Patrick"),
            ),
            year=2026,
            title="OlmoEarth v1.2: A more efficient family of OlmoEarth models",
            apa_title="OlmoEarth v1.2: A more efficient family of OlmoEarth models",
            source_id="olmoearth-v12",
            doi="10.48550/arXiv.2605.20804",
            container="arXiv",
            eprint="2605.20804",
            arxiv_class="cs.CV",
        ),
        Reference(
            id="herzog2025",
            label="OlmoEarth: the original report that the v1.2 report builds on",
            kind="preprint",
            authors=(
                ("Herzog", "Henry"), ("Bastani", "Favyen"), ("Zhang", "Yawen"), ("Tseng", "Gabriel"), ("Redmon", "Joseph"),
                ("Sablon", "Hadrien"), ("Park", "Ryan"), ("Morrison", "Jacob"), ("Buraczynski", "Alexandra"),
                ("Farley", "Karen"), ("Hansen", "Joshua"), ("Howe", "Andrew"), ("Johnson", "Patrick Alan"),
                ("Otterlee", "Mark"), ("Schmitt", "Ted"), ("Pitelka", "Hunter"), ("Daspit", "Stephen"),
                ("Ratner", "Rachel"), ("Wilhelm", "Christopher"), ("Wood", "Sebastian"), ("Jacobi", "Mike"),
                ("Kerner", "Hannah"), ("Shelhamer", "Evan"), ("Farhadi", "Ali"), ("Krishna", "Ranjay"),
                ("Beukema", "Patrick"),
            ),
            year=2025,
            title="OlmoEarth: Stable Latent Image Modeling for Multimodal Earth Observation",
            apa_title="OlmoEarth: Stable latent image modeling for multimodal Earth observation",
            source_id="olmoearth-v1",
            doi="10.48550/arXiv.2511.13655",
            container="arXiv",
            eprint="2511.13655",
            arxiv_class="cs.CV",
        ),
        Reference(
            id="drusch2012",
            label="Sentinel-2: the imagery",
            kind="article",
            authors=(
                ("Drusch", "M."), ("Del Bello", "U."), ("Carlier", "S."), ("Colin", "O."), ("Fernandez", "V."),
                ("Gascon", "F."), ("Hoersch", "B."), ("Isola", "C."), ("Laberinti", "P."), ("Martimort", "P."),
                ("Meygret", "A."), ("Spoto", "F."), ("Sy", "O."), ("Marchese", "F."), ("Bargellini", "P."),
            ),
            year=2012,
            title="Sentinel-2: ESA's Optical High-Resolution Mission for GMES Operational Services",
            apa_title="Sentinel-2: ESA's optical high-resolution mission for GMES operational services",
            source_id="drusch-2012",
            doi="10.1016/j.rse.2011.11.026",
            container="Remote Sensing of Environment",
            volume="120",
            pages="25-36",
        ),
    )
}

# The credit lines, word for word. {years} is the year of each image the map was made from.
SENTINEL_CREDIT = "Contains modified Copernicus Sentinel data {years}"
WORLDCOVER_CREDIT = (
    "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium"
)

# Which reports describe each OlmoEarth base model (the repository's own model summary says so).
OLMOEARTH_REPORTS: dict[str, tuple[str, ...]] = {
    "v1": ("herzog2025",),
    "v1.2": ("tseng2026", "herzog2025"),
}
