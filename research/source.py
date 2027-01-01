"""Cross-check IBGE's national IPCA level against the BCB monthly publication."""
from datetime import datetime
from decimal import Decimal
import json

LEVEL = ("https://servicodados.ibge.gov.br/api/v3/agregados/1737/periodos/all/"
         "variaveis/2266?localidades=N1%5Ball%5D")
RATES = ("https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados?"
         "formato=json&dataInicial=01/01/2018")
BASE = "201808"


def allowed(url):
    return url in (LEVEL, RATES)


def hundredths(value):
    number = Decimal(value) * 100
    if not number.is_finite() or number != number.to_integral_value():
        raise ValueError("Expected monthly values with at most two decimal places")
    return int(number)


def collect(get):
    [variable] = json.loads(get(LEVEL))
    [result] = variable["resultados"]
    [series] = result["series"]
    area = series["localidade"]
    if (variable["id"] != "2266" or area["id"] != "1" or area["nivel"]["id"] != "N1"
            or area["nome"] != "Brasil" or result["classificacoes"]):
        raise ValueError("Expected the all-items national IPCA index")
    levels = {k: hundredths(v) for k, v in series["serie"].items() if k >= BASE}
    rates = {}
    for entry in json.loads(get(RATES)):
        month = datetime.strptime(entry["data"], "%d/%m/%Y").strftime("%Y%m")
        if month in rates:
            raise ValueError("Duplicate monthly rate")
        if month > BASE:
            rates[month] = hundredths(entry["valor"])
    if set(levels) != set(rates) | {BASE}:
        raise ValueError("IBGE and BCB coverage differs. Retry after both releases.")
    return [dict(key=k, index_hundredths=levels[k], monthly_bp=rates.get(k))
            for k in sorted(levels)]


def compound(rows):
    factor = Decimal(1)
    for r in rows[1:]:
        factor *= 1 + Decimal(r["monthly_bp"]) / 10000
    return factor


def validate(rows, stamp, urls):
    if (urls != [LEVEL, RATES] or len(rows) < 2 or rows[0]["key"] != BASE
            or rows[0]["monthly_bp"] is not None):
        raise ValueError("Missing index anchor or publication")
    for i, row in enumerate(rows):
        if set(row) != {"key", "index_hundredths", "monthly_bp"}:
            raise ValueError("Unexpected price index fields")
        month = datetime.strptime(row["key"], "%Y%m").date()
        level = row["index_hundredths"]
        if month > stamp or type(level) is not int or level <= 0:
            raise ValueError("Invalid index date or level")
        if ((month.year - 2018) * 12 + month.month - 8 != i
                or row["key"] != month.strftime("%Y%m")):
            raise ValueError("Expected consecutive months from August 2018")
        if i:
            rate = row["monthly_bp"]
            implied = (Decimal(level) / rows[i - 1]["index_hundredths"] - 1) * 10000
            if type(rate) is not int or abs(implied - rate) > 1:
                raise ValueError("Monthly IPCA movement differs by more than one basis point")
    direct = Decimal(rows[-1]["index_hundredths"]) / rows[0]["index_hundredths"]
    if abs(compound(rows) - direct) > Decimal("0.0001"):
        raise ValueError("Cumulative price changes differ by more than one basis point")


def check_progress(old, new):
    if new[-1]["key"] < old[-1]["key"]:
        raise ValueError("IPCA release went backwards")
