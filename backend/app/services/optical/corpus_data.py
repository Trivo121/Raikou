"""The notes: what the map's references say, in Raikou's own words, each sentence tied to its source.

Every external source here was read against the live document on 2026-11-19: the two WorldCover
reports as text (so each figure below is checked against its table), the two SentiWiki pages and the
NASA page as rendered, and the three papers by their DOI records (and, for Zha et al., their
abstract). The sources added for "Cite this map" (the Sentinel legal notice, the OlmoEarth licence and
its two reports, Drusch et al.) were read the same day: the notice and the licence in full, the reports
and Drusch et al. by their records. Nothing is copied: a sentence states a fact and says where it is. A claim that rests on
Raikou itself cites ``raikou`` and names the file or record field, and the tests tie its numbers to
the code.

Adding a note: write the sentences, give each one the source and the place in it, list every number
in it in ``numbers``, and add an alias for each way a person would ask for it. ``tests/data/
optical_corpus_golden.json`` holds the questions each note must answer and the ones it must leave
alone; add the question there first.
"""

from __future__ import annotations

from app.services.optical.corpus import Claim, Entry, Source

VERIFIED = "2026-11-19"
_S3 = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs"

SOURCES: dict[str, Source] = {
    s.id: s
    for s in (
        Source(
            id="raikou",
            title="Raikou's own code and release record",
            kind="first-party",
            url=None,
            verified_on=VERIFIED,
            checked="Each claim that cites it names the file or record field; the tests tie the numbers to the code.",
        ),
        Source(
            id="wc-zenodo",
            title="ESA WorldCover 10 m 2021 v200 (Zenodo record)",
            kind="dataset record",
            url="https://zenodo.org/records/7254221",
            publisher="Zenodo; ESA WorldCover consortium (16 authors, the first Daniele Zanaga)",
            version="v200, published 2022-10-28",
            license="CC BY 4.0",
            citation="doi:10.5281/zenodo.7254221",
            verified_on=VERIFIED,
            checked="Record page: title, version, licence, DOI, date and the product description.",
        ),
        Source(
            id="cc-by-4",
            title="Attribution 4.0 International (CC BY 4.0), licence deed",
            kind="web page",
            url="https://creativecommons.org/licenses/by/4.0/",
            publisher="Creative Commons",
            verified_on=VERIFIED,
            checked="Deed page: what a reuser may do and the conditions (credit, link to the licence, say if changed, no implied endorsement).",
        ),
        Source(
            id="wc-pum",
            title="ESA WorldCover Product User Manual, version 2.0",
            kind="report (PDF)",
            url=f"{_S3}/WorldCover_PUM_V2.0.pdf",
            publisher="ESA WorldCover consortium",
            version="2.0, last modified 2022-10-24",
            verified_on=VERIFIED,
            checked="Read as text: Section 3.3.1 and Table 3 (the 11 classes and their definitions, p. 15).",
        ),
        Source(
            id="wc-pvr",
            title="ESA WorldCover Product Validation Report, version 2.0",
            kind="report (PDF)",
            url=f"{_S3}/WorldCover_PVR_V2.0.pdf",
            publisher="ESA WorldCover consortium (book captain Nandika Tsendbazar, Wageningen University)",
            version="2.0, last modified 2022-10-25",
            verified_on=VERIFIED,
            checked=(
                "Read as text: Section 1.1 (p. 7), Section 2.1 (pp. 10-14), Section 3.1 with Tables 2 and 3 (pp. 15-16), "
                "Section 5 (p. 23) and Table A2.4 for Asia (p. 29); the figures below were read from its tables."
            ),
        ),
        Source(
            id="s2-mission",
            title="S2 Mission (SentiWiki, European Space Agency)",
            kind="web page",
            url="https://sentiwiki.copernicus.eu/web/s2-mission",
            publisher="ESA, Copernicus",
            verified_on=VERIFIED,
            checked="Page text: the revisit statement, the band groups by resolution, the swath, the band table.",
        ),
        Source(
            id="s2-processing",
            title="S2 Processing (SentiWiki, European Space Agency)",
            kind="web page",
            url="https://sentiwiki.copernicus.eu/web/s2-processing",
            publisher="ESA, Copernicus",
            verified_on=VERIFIED,
            checked="Page text: what Level-2A is, the scene classification table (Table 3), the dilation of clouds, shadows and snow.",
        ),
        Source(
            id="nasa-ndvi",
            title="Measuring Vegetation (NDVI & EVI)",
            kind="web page",
            url="https://science.nasa.gov/earth/earth-observatory/measuring-vegetation-ndvi-evi",
            publisher="NASA Earth Observatory (Weier & Herring, 2000; updated 2025-11-14)",
            verified_on=VERIFIED,
            checked="Page text: the formula, the range from -1 to +1 and the typical values for barren ground, shrub and grassland, and rainforest.",
        ),
        Source(
            id="xu-2006",
            title="Modification of normalised difference water index (NDWI) to enhance open water features in remotely sensed imagery",
            kind="journal article",
            url="https://doi.org/10.1080/01431160600589179",
            publisher="International Journal of Remote Sensing",
            citation="Xu, H. (2006). International Journal of Remote Sensing, 27(14), 3025-3033.",
            verified_on=VERIFIED,
            checked="Crossref record: title, author, journal, volume, issue, pages, year. The abstract was not read; only what the title says is used.",
        ),
        Source(
            id="zha-2003",
            title="Use of normalized difference built-up index in automatically mapping urban areas from TM imagery",
            kind="journal article",
            url="https://doi.org/10.1080/01431160304987",
            publisher="International Journal of Remote Sensing",
            citation="Zha, Y., Gao, J., & Ni, S. (2003). International Journal of Remote Sensing, 24(3), 583-594.",
            verified_on=VERIFIED,
            checked="Crossref record, and the abstract as OpenAlex gives it: NDBI proposed to automate mapping of built-up areas, used with NDVI.",
        ),
        Source(
            id="olofsson-2014",
            title="Good practices for estimating area and assessing accuracy of land change",
            kind="journal article",
            url="https://doi.org/10.1016/j.rse.2014.02.015",
            publisher="Remote Sensing of Environment",
            citation="Olofsson, P., Foody, G. M., Herold, M., Stehman, S. V., Woodcock, C. E., & Wulder, M. A. (2014). Remote Sensing of Environment, 148, 42-57.",
            verified_on=VERIFIED,
            checked="Crossref record, and its abstract as Semantic Scholar summarises it: recommendations on sampling design, response design and analysis, including class areas from reference classifications and confidence intervals.",
        ),
        Source(
            id="olofsson-2025",
            title="Accuracy and area estimation (Comprehensive Remote Sensing, 2nd edition)",
            kind="book chapter",
            url="https://ntrs.nasa.gov/citations/20250004331",
            publisher="Elsevier; NASA Technical Reports Server 20250004331 (public use permitted)",
            citation="Olofsson, P. (2025). Accuracy and area estimation. In Comprehensive Remote Sensing (2nd ed.). Elsevier.",
            verified_on=VERIFIED,
            checked="Read as text: the introduction on pixel counting, where a mapped area 'might be considerably different from the actual area'.",
        ),
        # The sources behind "Cite this map" (citation_data.py): the credit and licence wording, and the references.
        Source(
            id="sentinel-notice",
            title="Legal notice on the use of Copernicus Sentinel Data and Service Information",
            kind="report (PDF)",
            url="https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice",
            publisher="European Commission, DG for Internal Market, Industry, Entrepreneurship and SMEs (Space Policy, Copernicus and Defence)",
            version="2 pages, file dated 2016-04-28",
            verified_on=VERIFIED,
            checked=(
                "Read as text: the notice to give when Sentinel data are communicated or distributed ('Copernicus Sentinel data [Year]') and the "
                "wording when they have been adapted or modified ('Contains modified Copernicus Sentinel data [Year]'). The Copernicus Data "
                "Space Ecosystem terms name this notice as the one that governs."
            ),
        ),
        Source(
            id="olmoearth-licence",
            title="OlmoEarth Artifact License (LICENSE.txt in the OlmoEarth-v1_2-Base repository)",
            kind="web page",
            url="https://huggingface.co/allenai/OlmoEarth-v1_2-Base/raw/main/LICENSE.txt",
            publisher="Allen Institute for AI (Ai2)",
            version="repository revision 2e99a73, 2026-09-04",
            license="OlmoEarth Artifact License",
            verified_on=VERIFIED,
            checked="Read in full: section 1 (use rights), section 2 (use restrictions) and section 3 (distribution: cite Ai2 as the source, keep the restrictions in downstream distribution).",
        ),
        Source(
            id="olmoearth-v12",
            title="OlmoEarth v1.2: A more efficient family of OlmoEarth models",
            kind="preprint",
            url="https://arxiv.org/abs/2605.20804",
            publisher="arXiv (Allen Institute for AI)",
            version="arXiv:2605.20804v3, revised 2026-08-14",
            verified_on=VERIFIED,
            checked=(
                "arXiv record: title, the 11 authors in order and the submission history; the PDF's first page (byline 'Team OlmoEarth'). "
                "The OlmoEarth-v1_2-Base model card names this report, and the OlmoEarth repository asks that a model be cited by its report."
            ),
        ),
        Source(
            id="olmoearth-v1",
            title="OlmoEarth: Stable Latent Image Modeling for Multimodal Earth Observation",
            kind="preprint",
            url="https://arxiv.org/abs/2511.13655",
            publisher="arXiv (Allen Institute for AI)",
            version="arXiv:2511.13655v1, 2025-11-17",
            verified_on=VERIFIED,
            checked="arXiv record: title, the 26 authors in order, a single version and no journal reference. The OlmoEarth repository calls it the original report.",
        ),
        Source(
            id="drusch-2012",
            title="Sentinel-2: ESA's Optical High-Resolution Mission for GMES Operational Services",
            kind="journal article",
            url="https://doi.org/10.1016/j.rse.2011.11.026",
            publisher="Remote Sensing of Environment",
            citation="Drusch, M., et al. (2012). Remote Sensing of Environment, 120, 25-36.",
            verified_on=VERIFIED,
            checked="Crossref record: title, the 15 authors in order, journal, volume, pages and year.",
        ),
    )
}


def _c(text: str, *cites: tuple[str, str], numbers: tuple[str, ...] = (), bullet: bool = False) -> Claim:
    return Claim(text, tuple(cites), numbers, bullet)


_RAIKOU_REMAP = ("raikou", "training/optical_phase0/raikou_phase0/config.py (WORLDCOVER_REMAP)")
_RAIKOU_LIMITS = ("raikou", "backend/app/services/optical/record.py (limitations)")
_RAIKOU_INDICES = ("raikou", "backend/app/services/optical/indices.py")
_PUM_T3 = ("wc-pum", "Table 3 (p. 15)")
_PVR_T2 = ("wc-pvr", "Table 2 (p. 15)")
_PVR_T3 = ("wc-pvr", "Table 3 (p. 16)")
_PVR_S31 = ("wc-pvr", "Section 3.1 (p. 15)")

_WC_NOT_RAIKOU = (
    "That is WorldCover's accuracy against independent reference samples. It is not the accuracy of Raikou's map, "
    "whose scores are agreement with WorldCover-derived labels."
)
_INDEX_POINTER = "To see this run's values, ask for its spectral indices."

ENTRIES: tuple[Entry, ...] = (
    # ------------------------------------------------------------------ WorldCover, the reference map
    Entry(
        id="worldcover-what",
        title="What ESA WorldCover 2021 is",
        aliases=(
            "What is WorldCover?", "worldcover", "world cover", "esa worldcover", "worldcover 2021", "worldcover v200",
            "reference map", "reference product", "tell me about worldcover", "what satellite data does worldcover use",
        ),
        claims=(
            _c(
                "ESA WorldCover 2021 (version v200) is a global land-cover map for 2021 at 10 m resolution, made from "
                "Sentinel-1 radar and Sentinel-2 optical imagery, with 11 land-cover classes.",
                ("wc-zenodo", "description"), ("wc-pum", "Section 3.3.1 (p. 14)"),
                numbers=("2021", "10", "1", "2", "11"),
            ),
            _c(
                "Its classes are defined with the United Nations FAO Land Cover Classification System, and the map is "
                "published under the CC BY 4.0 licence.",
                ("wc-zenodo", "description"), ("wc-zenodo", "licence"), ("wc-pum", "Section 3.3.1 (p. 14)"),
                numbers=("4.0",),
            ),
            _c(
                "Raikou reads it onto each run's 10 m grid and regroups its 11 classes into five; that regrouped map is "
                "the reference against which every Raikou score and agreement figure is measured.",
                _RAIKOU_REMAP, ("raikou", "training/optical_phase0/raikou_phase0/worldcover.py"),
                numbers=("10", "11"),
            ),
        ),
        follow_ups=("How accurate is WorldCover 2021?", "How does Raikou group WorldCover's classes?"),
    ),
    Entry(
        id="worldcover-classes",
        title="How Raikou groups WorldCover's classes",
        aliases=(
            "How does Raikou group WorldCover's classes?", "class mapping", "regroup", "remap", "remapped", "five classes",
            "which class is pasture", "pasture", "pastures", "grazing land", "shrubland", "mangroves", "mangrove", "moss",
            "lichen", "snow and ice", "tree cover", "grassland", "worldcover classes", "which classes does worldcover have",
            "how many classes does worldcover have", "forest & natural vegetation", "forest and natural vegetation",
        ),
        claims=(
            _c(
                "WorldCover has 11 classes: tree cover, shrubland, grassland, cropland, built-up, bare or sparse "
                "vegetation, snow and ice, permanent water bodies, herbaceous wetland, mangroves, and moss and lichen.",
                _PUM_T3, _PVR_T2, numbers=("11",),
            ),
            _c(
                "Raikou regroups them into five: tree cover, shrubland, grassland and mangroves become Forest & natural "
                "vegetation; cropland becomes Agriculture; built-up stays Built-up; bare or sparse vegetation and moss "
                "and lichen become Barren / wasteland; permanent water bodies and herbaceous wetland become Water "
                "bodies & wetlands.",
                _RAIKOU_REMAP,
            ),
            _c(
                "Snow and ice is not one of Raikou's classes: those pixels are ignored in training, and areas with a lot "
                "of snow are outside what the model was built for.",
                ("raikou", "training/optical_phase0/raikou_phase0/config.py (comment above WORLDCOVER_REMAP)"),
            ),
            _c(
                "WorldCover counts pastures as grassland, so in Raikou grazing land appears under Forest & natural "
                "vegetation and not under Agriculture.",
                ("wc-pum", "Table 3 (p. 15), grassland"), _RAIKOU_REMAP,
            ),
        ),
        follow_ups=("What does WorldCover count as cropland?", "What does WorldCover count as built-up?"),
    ),
    Entry(
        id="worldcover-cropland",
        title="What WorldCover counts as cropland",
        aliases=(
            "What does WorldCover count as cropland?", "cropland", "croplands", "crop land", "crops", "agriculture",
            "agricultural land", "farmland", "farm land", "worldcover cropland", "fallow",
        ),
        claims=(
            _c(
                "In WorldCover, cropland is land with annual crops that are sown or planted and can be harvested at least "
                "once within 12 months of sowing.",
                ("wc-pum", "Table 3 (p. 15), cropland"), numbers=("12",),
            ),
            _c(
                "Perennial woody crops are not cropland there: plantations such as oil palm or olive trees count as tree "
                "cover (or shrubland), and greenhouses count as built-up.",
                ("wc-pum", "Table 3 (p. 15), cropland and tree cover"),
            ),
            _c(
                "Fields left uncultivated during the reference year can be mapped as grassland, and the validation report "
                "shows non-cultivated land being mapped as bare or sparse vegetation, so fallow fields may not show up as "
                "cropland.",
                ("wc-pum", "Table 3 (p. 15), grassland"), ("wc-pvr", "Section 3.2 (p. 18)"),
            ),
            _c("In Raikou, Agriculture is WorldCover's cropland class and nothing else.", _RAIKOU_REMAP),
        ),
        follow_ups=("Why does a single image date limit cropland?", "How accurate is WorldCover for each class?"),
    ),
    Entry(
        id="worldcover-builtup",
        title="What WorldCover counts as built-up",
        aliases=(
            "What does WorldCover count as built-up?", "built-up", "built up", "builtup", "urban", "settlement", "buildings",
            "roads", "worldcover built-up", "urban green", "parks",
        ),
        claims=(
            _c(
                "In WorldCover, built-up is land covered by buildings, roads and other man-made structures such as "
                "railways, including both residential and industrial buildings.",
                ("wc-pum", "Table 3 (p. 15), built-up"),
            ),
            _c(
                "Urban green space such as parks and sports facilities is not built-up, and waste dumps and extraction "
                "sites are counted as bare ground.",
                ("wc-pum", "Table 3 (p. 15), built-up"),
            ),
            _c("Raikou's Built-up class is this class unchanged.", _RAIKOU_REMAP),
        ),
        follow_ups=("What is NDBI?", "How accurate is WorldCover for each class?"),
    ),
    Entry(
        id="worldcover-bare",
        title="What WorldCover counts as bare or sparse vegetation",
        aliases=(
            "What does WorldCover count as bare ground?", "bare", "bare ground", "sparse vegetation", "barren", "wasteland",
            "bare soil", "sand", "rock", "worldcover bare", "barren / wasteland",
        ),
        claims=(
            _c(
                "In WorldCover, bare or sparse vegetation is land with exposed soil, sand or rock that never has more than "
                "10% vegetation cover at any time of the year.",
                ("wc-pum", "Table 3 (p. 15), bare / sparse vegetation"), numbers=("10",),
            ),
            _c(
                "Moss and lichen is a separate WorldCover class, and Raikou puts both under Barren / wasteland.",
                ("wc-pum", "Table 3 (p. 15)"), _RAIKOU_REMAP,
            ),
            _c(
                "Land that is bare for only part of the year, such as a field between harvests, is not bare in this sense.",
                ("wc-pum", "Table 3 (p. 15), bare / sparse vegetation"),
            ),
        ),
        follow_ups=("What does WorldCover count as cropland?",),
    ),
    Entry(
        id="worldcover-water",
        title="What WorldCover counts as water and wetland",
        aliases=(
            "What does WorldCover count as water?", "water", "water bodies", "permanent water", "permanent water bodies",
            "lake", "lakes", "river", "rivers", "reservoir", "wetland", "wetlands", "herbaceous wetland", "marsh",
            "worldcover water", "worldcover wetland", "water bodies & wetlands",
        ),
        claims=(
            _c(
                "In WorldCover, permanent water bodies are lakes, reservoirs and rivers that are covered by water for most "
                "of the year, defined as more than 9 months, whether the water is fresh or salt.",
                ("wc-pum", "Table 3 (p. 15), permanent water bodies"), numbers=("9",),
            ),
            _c(
                "Herbaceous wetland is land dominated by natural herbaceous plants (cover of 10% or more) that is "
                "permanently or regularly flooded by fresh, brackish or salt water; mangroves and swamp forests are "
                "classed separately.",
                ("wc-pum", "Table 3 (p. 15), herbaceous wetland"), numbers=("10",),
            ),
            _c("Raikou's Water bodies & wetlands class combines these two.", _RAIKOU_REMAP),
            _c(
                "Land that is under water for only part of the year, such as a floodplain, is not permanent water in "
                "WorldCover, which is one reason Raikou and WorldCover can disagree about water.",
                ("wc-pum", "Table 3 (p. 15), permanent water bodies"), _RAIKOU_LIMITS,
            ),
        ),
        follow_ups=("Why can water disagree on flooded land?",),
    ),
    Entry(
        id="worldcover-accuracy",
        title="How accurate WorldCover 2021 is",
        aliases=(
            "How accurate is WorldCover 2021?", "worldcover accuracy", "is worldcover accurate", "is worldcover right",
            "is worldcover reliable", "how good is worldcover", "how accurate is worldcover", "worldcover overall accuracy",
            "worldcover asia", "worldcover continent", "worldcover error", "worldcover validation accuracy",
            "can i trust worldcover", "overall accuracy",
        ),
        claims=(
            _c(
                "WorldCover's own validation report gives the 2021 map a global overall accuracy of 76.7 ± 0.5%, measured "
                "against reference samples.",
                _PVR_S31, _PVR_T3, numbers=("2021", "76.7", "0.5"),
            ),
            _c(
                "By continent the report gives between 72.5% and 82.1%, with Asia the highest at 82.1 ± 1.0%.",
                _PVR_T3, numbers=("72.5", "82.1", "1.0"),
            ),
            _c(
                "The report lists Eurasia separately from Asia, so its Figure 1 shows where the Asia figure applies.",
                _PVR_T3, ("wc-pvr", "Figure 1 (p. 11)"), numbers=("1",),
            ),
            _c(
                "For comparison, the earlier 2020 version of the map (v100) scored 74.4% overall.",
                ("wc-pvr", "Section 1.1 (p. 7)"), numbers=("2020", "74.4"),
            ),
            _c(
                "The estimate comes from a stratified random sample of reference sites and is corrected for how those sites "
                "were drawn, with 95% confidence intervals.",
                ("wc-pvr", "Section 2.1.3 (p. 14)"), ("wc-pvr", "Table 2 caption (p. 15)"), numbers=("95",),
            ),
        ),
        note=_WC_NOT_RAIKOU,
        follow_ups=("How accurate is WorldCover for each class?", "Is agreement the same as accuracy?", "How was WorldCover validated?"),
    ),
    Entry(
        id="worldcover-class-accuracy",
        title="How accurate WorldCover is for each class",
        aliases=(
            "How accurate is WorldCover for each class?", "class accuracy", "per class accuracy", "accuracy by class",
            "users accuracy", "user's accuracy", "producers accuracy", "producer's accuracy", "commission error",
            "omission error", "worldcover cropland accuracy", "is worldcover accurate for cropland",
            "worldcover built-up accuracy", "is worldcover accurate for built-up", "worldcover wetland accuracy",
            "worldcover water accuracy", "which worldcover classes are weak", "how reliable is worldcover for water",
            "how reliable is worldcover for cropland", "how reliable is worldcover for built-up",
        ),
        claims=(
            _c(
                "The validation report finds high accuracy for tree cover, cropland, bare or sparse vegetation, permanent "
                "water and snow and ice, moderate accuracy for grassland and built-up, and lower accuracy for shrubland, "
                "herbaceous wetland and moss and lichen.",
                _PVR_S31,
            ),
            _c(
                "User's accuracy is 100 minus the commission error and producer's accuracy is 100 minus the omission error: "
                "a low user's accuracy means a class is often mapped where it is not, and a low producer's accuracy means "
                "real examples of the class are often missed.",
                ("wc-pvr", "Section 3.1 (p. 16)"), numbers=("100",),
            ),
            _c("Tree cover: user's 80.0%, producer's 91.9%.", _PVR_T2, numbers=("80.0", "91.9"), bullet=True),
            _c("Shrubland: user's 49.1%, producer's 46.9%.", _PVR_T2, numbers=("49.1", "46.9"), bullet=True),
            _c("Grassland: user's 71.9%, producer's 66.7%.", _PVR_T2, numbers=("71.9", "66.7"), bullet=True),
            _c("Cropland: user's 80.6%, producer's 79.3%.", _PVR_T2, numbers=("80.6", "79.3"), bullet=True),
            _c("Built-up: user's 65.9%, producer's 73.2%.", _PVR_T2, numbers=("65.9", "73.2"), bullet=True),
            _c("Bare or sparse vegetation: user's 92.1%, producer's 82.5%.", _PVR_T2, numbers=("92.1", "82.5"), bullet=True),
            _c("Permanent water bodies: user's 89.4%, producer's 86.4%.", _PVR_T2, numbers=("89.4", "86.4"), bullet=True),
            _c("Herbaceous wetland: user's 30.5%, producer's 44.6%.", _PVR_T2, numbers=("30.5", "44.6"), bullet=True),
            _c(
                "These are global figures; the report also gives a confusion table for each continent in its Annex 2.",
                ("wc-pvr", "Annex 2 (from p. 27)"), numbers=("2",),
            ),
        ),
        note=_WC_NOT_RAIKOU,
        follow_ups=("How accurate is WorldCover 2021?", "How was WorldCover validated?"),
    ),
    Entry(
        id="worldcover-validation",
        title="How WorldCover was validated",
        aliases=(
            "How was WorldCover validated?", "validation", "validated", "reference samples", "validation samples",
            "validation dataset", "sampling", "independent validation",
        ),
        claims=(
            _c(
                "The validation used a global sample of 100 m by 100 m sites chosen by stratified random sampling, each "
                "split into 10 m cells that regional experts labelled by looking at very-high-resolution imagery.",
                ("wc-pvr", "Section 2.1.1 (pp. 10-11)"), ("wc-pvr", "Section 2.1.2 (p. 13)"), numbers=("100", "10"),
            ),
            _c(
                "The sample was updated for 2021 by revisiting 4,410 sites, about 2,200 chosen at random and the rest "
                "because change was likely.",
                ("wc-pvr", "Section 2.1.2 (pp. 12-13)"), numbers=("2021", "4410", "2200"),
            ),
            _c(
                "The reference labels describe 2015 to 2019 and were checked and updated for 2021; the dataset is not "
                "public, so it stays independent for validating maps.",
                ("wc-pvr", "Section 2.1.1 (p. 11)"), ("wc-pvr", "Section 2.1.2 (p. 13)"), numbers=("2015", "2019", "2021"),
            ),
            _c(
                "Because the labels come from imagery, positional shifts between image sources can affect the results, "
                "which the report says itself.",
                ("wc-pvr", "Section 2.1.2 (p. 13)"),
            ),
        ),
        follow_ups=("How accurate is WorldCover 2021?",),
    ),
    Entry(
        id="worldcover-change",
        title="Whether WorldCover 2020 and 2021 show change",
        aliases=(
            "Can WorldCover 2020 and 2021 be compared for change?", "worldcover change", "worldcover 2020 version", "compare worldcover 2020 and 2021",
            "worldcover versions", "worldcover v100", "change since worldcover", "worldcover land cover change",
        ),
        claims=(
            _c(
                "WorldCover 2020 (version v100) and 2021 (version v200) were made with different versions of the algorithm, "
                "so differences between them include real land-cover change and changes in the method.",
                ("wc-pvr", "Section 1.1 (p. 7)"), ("wc-zenodo", "description"), numbers=("2020", "2021"),
            ),
            _c(
                "The validation report concludes that the two versions cannot be compared to identify changes in land cover.",
                ("wc-pvr", "Section 5 (p. 23)"),
            ),
            _c(
                "The same care applies to Raikou: where its map and WorldCover 2021 differ, the difference can be real change "
                "since 2021, an error in either map, or a difference in method, so Raikou calls them differences and does not "
                "detect change.",
                _RAIKOU_LIMITS, ("wc-pvr", "Section 5 (p. 23)"), numbers=("2021",),
            ),
        ),
        follow_ups=("What does the Differs from WorldCover layer show?",),
    ),
    Entry(
        id="worldcover-licence",
        title="WorldCover's licence, authors and release",
        aliases=(
            "What licence is WorldCover under?", "worldcover licence", "worldcover license", "is worldcover free",
            "Is ESA WorldCover free to use?", "who made worldcover", "who made esa worldcover", "when was worldcover released",
            "worldcover authors", "worldcover doi", "cc by", "cc by 4.0", "creative commons", "can i reuse worldcover",
        ),
        claims=(
            _c(
                "WorldCover 2021 v200 is published under the Creative Commons Attribution 4.0 International licence (CC BY 4.0).",
                ("wc-zenodo", "description"), ("wc-zenodo", "licence"), ("cc-by-4", "deed"), numbers=("2021", "4.0"),
            ),
            _c(
                "That licence lets you copy, share and adapt the map for any purpose, including commercial use, as long as you "
                "credit the creators, link to the licence and say whether you changed it.",
                ("cc-by-4", "deed"),
            ),
            _c(
                "The record was published on Zenodo on 28 October 2022 by the WorldCover consortium, with 16 listed authors, the "
                "first being Daniele Zanaga.",
                ("wc-zenodo", "record page"), ("wc-pvr", "Section 1.1 (p. 7)"), numbers=("28", "2022", "16"),
            ),
            _c("Its DOI is 10.5281/zenodo.7254221.", ("wc-zenodo", "record page"), numbers=("10.5281",)),
        ),
        follow_ups=("What is WorldCover?",),
    ),
    # ------------------------------------------------------------------ reading Raikou's numbers and layers
    Entry(
        id="agreement-not-accuracy",
        title="Whether agreement is the same as accuracy",
        aliases=(
            "Is agreement the same as accuracy?", "agreement vs accuracy", "agreement and accuracy", "is agreement accuracy",
            "difference between agreement and accuracy", "what does agreement mean", "agreement with worldcover", "ground truth", "field verified",
            "field-verified accuracy", "truth", "reference label",
        ),
        claims=(
            _c(
                "Raikou's scores and benchmark figures are agreement with WorldCover-2021-derived labels on held-out Indian "
                "tiles; they are not accuracy against the ground.",
                _RAIKOU_LIMITS, numbers=("2021",),
            ),
            _c(
                "WorldCover is itself a map with errors: its own validation puts its global overall accuracy at 76.7%, so a "
                "pixel where Raikou and WorldCover agree can still be wrong, and a pixel where they differ may be one where "
                "WorldCover is the map that is wrong.",
                _PVR_T3, numbers=("76.7",),
            ),
            _c(
                "Measuring accuracy needs reference data collected independently of both maps, such as the expert-labelled "
                "samples WorldCover was validated with; Raikou has no such samples.",
                ("wc-pvr", "Section 2.1.1 (p. 10)"), ("olofsson-2014", "abstract"), _RAIKOU_LIMITS,
            ),
        ),
        follow_ups=("How accurate is WorldCover 2021?", "Why is mapped area not an estimate?"),
    ),
    Entry(
        id="weak-spots",
        title="What the Weak spots layer shows",
        aliases=(
            "What does the Weak spots layer show?", "weak spots", "weak spot", "weak spots layer", "low score", "low confidence",
            "uncertain pixels", "red and amber",
        ),
        claims=(
            _c(
                "Weak spots marks pixels where the model's score is low: red for a score below 50%, amber for 50 to 69%, and "
                "grey for pixels with no clear observation.",
                ("raikou", "backend/app/services/optical/trust.py (WEAK, UNSURE)"), numbers=("50", "69"),
            ),
            _c(
                "The score is the model's calibrated agreement with WorldCover-derived labels, not accuracy, so a low score is "
                "a place to look first and not a place where the map is certainly wrong.",
                ("raikou", "model release (calibration meaning)"),
            ),
            _c(
                "Switch to True colour, or use Compare, to see what the ground looks like at those places.",
                ("raikou", "the optical page's layer bar"),
            ),
        ),
        follow_ups=("What does the Differs from WorldCover layer show?",),
    ),
    Entry(
        id="differs-layer",
        title="What the Differs from WorldCover layer shows",
        aliases=(
            "What does the Differs from WorldCover layer show?", "differs from worldcover", "differs layer",
            "differences from worldcover", "worldcover differences", "magenta", "cyan", "magenta pixels", "cyan pixels",
            "where does the map differ from worldcover",
        ),
        claims=(
            _c(
                "It marks pixels where Raikou's map and WorldCover 2021 give different classes: magenta for most differences "
                "and cyan where water is involved.",
                ("raikou", "backend/app/services/optical/trust.py (DIFFERS_COLORS)"), numbers=("2021",),
            ),
            _c(
                "A difference can be real change since 2021, an error in Raikou's map, or an error in WorldCover; Raikou does "
                "not detect change.",
                _RAIKOU_LIMITS, numbers=("2021",),
            ),
            _c(
                "Water differences are drawn apart because land that floods seasonally can look like water on the image date "
                "while WorldCover maps it as something else.",
                _RAIKOU_LIMITS,
            ),
        ),
        follow_ups=("Why can water disagree on flooded land?", "Can WorldCover 2020 and 2021 be compared for change?"),
    ),
    Entry(
        id="mapped-area",
        title="Why mapped area is not an estimate",
        aliases=(
            "Why is mapped area not an estimate?", "mapped area", "area estimate", "error-adjusted", "error adjusted",
            "pixel counting", "pixel count", "unbiased area", "area uncertainty", "area confidence interval",
            "why are areas not estimates", "is mapped area reliable",
        ),
        claims=(
            _c(
                "Areas in Raikou are mapped areas: the number of 10 m pixels given to a class, times the area of one pixel "
                "(0.0001 km²).",
                ("raikou", "backend/app/services/optical/zonal.py (AREA_NOTE)"), ("raikou", "backend/app/services/optical/indices.py (PIXEL_KM2)"),
                numbers=("10", "0.0001"),
            ),
            _c(
                "Adding up map pixels this way ignores classification errors, so the mapped area of a class can be "
                "considerably different from its true area.",
                ("olofsson-2025", "Introduction (p. 3)"),
            ),
            _c(
                "A defensible area estimate comes from a probability sample of reference data and carries a confidence "
                "interval.",
                ("olofsson-2014", "abstract (recommendations)"), ("olofsson-2025", "Introduction (p. 3)"),
            ),
            _c(
                "Raikou does not collect such a sample, which is why its areas are labelled mapped area and not error-adjusted "
                "estimates.",
                ("raikou", "backend/app/services/optical/zonal.py (AREA_NOTE)"),
            ),
        ),
        follow_ups=("Is agreement the same as accuracy?",),
    ),
    Entry(
        id="seasonal-water",
        title="Why water can disagree on flooded land",
        aliases=(
            "Why can water disagree on flooded land?", "seasonal flooding", "seasonally flooded", "floods seasonally",
            "flooded land", "flood", "salt flats", "salt flat", "floodplain", "floodplains", "paddy", "paddies", "rann",
            "why is water wrong", "why does water disagree", "water disagree",
        ),
        claims=(
            _c(
                "Land that floods seasonally, such as salt flats, floodplains and paddies, can look like water on an image "
                "taken while it is flooded, and Raikou can then map it as water.",
                _RAIKOU_LIMITS,
            ),
            _c(
                "WorldCover only calls land permanent water if it is covered for most of the year (more than 9 months), so "
                "the same ground can appear as bare land or cropland there.",
                ("wc-pum", "Table 3 (p. 15), permanent water bodies"), numbers=("9",),
            ),
            _c(
                "So agreement on water changes with the image date; check the true-colour image, and another date if you "
                "have one, before reading a water difference as an error.",
                _RAIKOU_LIMITS,
            ),
        ),
        follow_ups=("What does the Differs from WorldCover layer show?",),
    ),
    Entry(
        id="single-date",
        title="Why a single image date limits cropland",
        aliases=(
            "Why does a single image date limit cropland?", "single date", "one date", "single image", "crop calendar",
            "growing season", "seasonal stack", "multi-season", "cropland single date", "why is agriculture uncertain",
        ),
        claims=(
            _c(
                "One image sees the ground on one day, so it cannot tell cropland from bare or fallow land the way a time "
                "series can; Raikou's own record says cropland versus bare land is less reliable from a single date.",
                _RAIKOU_LIMITS,
            ),
            _c(
                "WorldCover defines cropland by what happens over 12 months (sown and harvestable at least once), not by what "
                "is visible on one day.",
                ("wc-pum", "Table 3 (p. 15), cropland"), numbers=("12",),
            ),
            _c(
                "Agriculture and Barren / wasteland deserve a second look in a single-date run.",
                _RAIKOU_LIMITS,
            ),
        ),
        follow_ups=("What does WorldCover count as cropland?",),
    ),
    Entry(
        id="pixel-10m",
        title="What a 10 m pixel is",
        aliases=(
            "What is a 10 m pixel?", "10 m pixel", "pixel", "pixels", "pixel size", "resolution", "spatial resolution",
            "10 m resolution", "how big is a pixel", "sieve", "small patches", "400 m2", "minimum mapping",
            "what the map cannot see",
        ),
        claims=(
            _c(
                "Each pixel of Raikou's map covers 10 m by 10 m of ground, which is 100 m² or 0.0001 km²; 100 pixels make one "
                "hectare.",
                ("raikou", "backend/app/services/optical/grid.py (RES_M)"), ("raikou", "backend/app/services/optical/indices.py (PIXEL_KM2)"),
                numbers=("10", "100", "0.0001"),
            ),
            _c(
                "Sentinel-2 records four bands at 10 m (B02, B03, B04 and B08); others, such as B11, are recorded at 20 m and "
                "are copied onto the 10 m grid, so each 20 m pixel fills four map pixels.",
                ("s2-mission", "band table"), ("raikou", "backend/app/services/optical/grid.py (module docstring)"),
                numbers=("2", "10", "20"),
            ),
            _c(
                "At this scale the map shows land cover, not objects: it does not detect or count buildings, vehicles or "
                "ships, and regions smaller than about 400 m² are merged into their neighbours by a sieve.",
                _RAIKOU_LIMITS, ("raikou", "training/optical_phase0/raikou_phase0/bundle.py (sieve_px = 4)"), numbers=("400",),
            ),
        ),
        follow_ups=("What is Sentinel-2?",),
    ),
    # ------------------------------------------------------------------ Sentinel-2
    Entry(
        id="sentinel-2",
        title="What Sentinel-2 is",
        aliases=(
            "What is Sentinel-2?", "sentinel-2", "sentinel 2", "sentinel2", "s2", "msi", "revisit", "revisit time",
            "how often does sentinel-2", "spectral bands", "bands", "swath", "which satellite", "copernicus sentinel-2",
            "wavelength", "wavelengths", "b04", "b08", "b11", "sentinel-2 resolution", "resolution of sentinel-2",
        ),
        claims=(
            _c(
                "Sentinel-2 is a Copernicus Earth-observation mission operated as a two-satellite constellation, whose "
                "instrument records 13 spectral bands.",
                ("s2-mission", "mission description"), numbers=("2", "13"),
            ),
            _c(
                "With two satellites it revisits the same place about every 5 days at the Equator, and each image strip is "
                "290 km wide.",
                ("s2-mission", "mission description"), numbers=("5", "290"),
            ),
            _c(
                "Four bands are recorded at 10 m (B02, B03, B04, B08), six at 20 m (B05, B06, B07, B8A, B11, B12) and three at "
                "60 m (B01, B09, B10).",
                ("s2-mission", "band groups by resolution"), numbers=("10", "20", "60"),
            ),
            _c(
                "Raikou's indices use B03 (about 560 nm, green), B04 (about 665 nm, red), B08 (about 833 nm, near-infrared) "
                "and B11 (about 1610 nm, shortwave infrared).",
                ("s2-mission", "Tables 3 and 4 (equivalent wavelengths)"), _RAIKOU_INDICES, numbers=("560", "665", "833", "1610"),
            ),
        ),
        follow_ups=("What is Level-2A?", "What is the scene classification layer?"),
    ),
    Entry(
        id="l2a-scl",
        title="Level-2A and the scene classification layer",
        aliases=(
            "What is Level-2A?", "What is the scene classification layer?", "l2a", "level-2a", "level 2a",
            "surface reflectance", "atmospheric correction", "sen2cor", "scl", "scene classification", "cloud mask",
            "cloud masking", "cloud shadow", "cirrus", "thin cirrus", "how are clouds masked", "how does raikou decide a pixel is clear", "clear pixel",
            "clear observation", "clear pixels",
        ),
        claims=(
            _c(
                "Level-2A is Sentinel-2 data after scene classification and atmospheric correction; its main product is "
                "surface reflectance, meaning the light reflected by the ground with the effect of the atmosphere corrected.",
                ("s2-processing", "Level-2A section"), numbers=("2",),
            ),
            _c(
                "The scene classification layer (SCL) gives every pixel one of 12 values: 0 no data, 1 saturated or defective, "
                "2 cast shadows, 3 cloud shadows, 4 vegetation, 5 not vegetated, 6 water, 7 unclassified, 8 cloud medium "
                "probability, 9 cloud high probability, 10 thin cirrus, 11 snow or ice.",
                ("s2-processing", "Table 3"),
                numbers=("12", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11"),
            ),
            _c(
                "In recent processing versions, clouds, cloud shadows and snow are widened by 80 m, 40 m and 20 m, so ground "
                "right next to a cloud can be masked too.",
                ("s2-processing", "scene classification section"), numbers=("80", "40", "20"),
            ),
            _c(
                "Raikou counts a pixel as not clear when its SCL value is 0, 1, 3, 8, 9, 10 or 11, or when its blue band (B02) "
                "is zero; it does not exclude 2 (cast shadows) or 7 (unclassified).",
                ("raikou", "backend/app/services/optical/process_api.py (SCL_INVALID)"),
                numbers=("0", "1", "3", "8", "9", "10", "11", "2", "7"),
            ),
            _c(
                "A date that is mostly cloudy is not used by the model; the run record lists which dates were used.",
                _RAIKOU_LIMITS,
            ),
        ),
        follow_ups=("What is Sentinel-2?",),
    ),
    # ------------------------------------------------------------------ the three indices
    Entry(
        id="ndvi",
        title="What NDVI is",
        aliases=(
            "What is NDVI?", "ndvi", "normalized difference vegetation index", "normalised difference vegetation index",
            "vegetation index", "greenness", "what does ndvi mean", "how is ndvi calculated", "ndvi formula", "ndvi values",
            "ndvi range", "high ndvi", "low ndvi", "negative ndvi", "interpret ndvi",
        ),
        claims=(
            _c(
                "NDVI, the normalised difference vegetation index, compares near-infrared light with visible light; Raikou "
                "computes it from Sentinel-2 as (B08 − B04) / (B08 + B04), near-infrared against red.",
                ("nasa-ndvi", "What is NDVI"), _RAIKOU_INDICES, numbers=("2",),
            ),
            _c(
                "Its value is always between −1 and +1: values of 0.1 and below mean barren ground such as rock, sand or snow, "
                "shrub and grassland sit around 0.2 to 0.3, and rainforest around 0.6 to 0.8.",
                ("nasa-ndvi", "value ranges"), numbers=("1", "0.1", "0.2", "0.3", "0.6", "0.8"),
            ),
            _c(
                "In Raikou's tables NDVI is the median over the clear pixels of each class on each date, so it describes the "
                "image on that date; it is not a field measurement or a second classifier.",
                ("raikou", "backend/app/services/optical/indices.py (module docstring)"),
            ),
        ),
        note=_INDEX_POINTER,
        follow_ups=("What is MNDWI?", "What is NDBI?"),
    ),
    Entry(
        id="mndwi",
        title="What MNDWI is",
        aliases=(
            "What is MNDWI?", "mndwi", "modified normalized difference water index", "modified normalised difference water index",
            "modified ndwi", "ndwi", "water index", "what does mndwi mean", "how is mndwi calculated", "mndwi formula",
        ),
        claims=(
            _c(
                "MNDWI, the modified normalised difference water index, was proposed by Xu (2006) as a modification of the "
                "NDWI to enhance open-water features.",
                ("xu-2006", "title"), numbers=("2006",),
            ),
            _c(
                "Raikou computes it as (B03 − B11) / (B03 + B11): green light against shortwave infrared.",
                _RAIKOU_INDICES,
            ),
            _c(
                "In Raikou's tables MNDWI is the median over the clear pixels of each class on each date, so it describes the "
                "image on that date; it is not a field measurement.",
                ("raikou", "backend/app/services/optical/indices.py (module docstring)"),
            ),
        ),
        note=_INDEX_POINTER,
        follow_ups=("What is NDVI?",),
    ),
    Entry(
        id="ndbi",
        title="What NDBI is",
        aliases=(
            "What is NDBI?", "ndbi", "normalized difference built-up index", "normalised difference built-up index",
            "built-up index", "what does ndbi mean", "how is ndbi calculated", "ndbi formula",
        ),
        claims=(
            _c(
                "NDBI, the normalised difference built-up index, was proposed by Zha, Gao and Ni (2003) to map built-up areas "
                "automatically from Landsat Thematic Mapper imagery, using the NDBI together with NDVI.",
                ("zha-2003", "abstract"), numbers=("2003",),
            ),
            _c(
                "Raikou computes it as (B11 − B08) / (B11 + B08): shortwave infrared against near-infrared; its own description "
                "says it responds to built-up and bare surfaces.",
                ("raikou", "backend/app/services/optical/indices.py (module docstring)"),
            ),
            _c(
                "In Raikou's tables NDBI is the median over the clear pixels of each class on each date, so it describes the "
                "image on that date; it is not a field measurement.",
                ("raikou", "backend/app/services/optical/indices.py (module docstring)"),
            ),
        ),
        note=_INDEX_POINTER,
        follow_ups=("What is NDVI?",),
    ),
)
