import csv
import json

from datetime import datetime
from pathlib import Path
from uuid import uuid4

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from moduly.przygotowanie_danych import KATALOG_PROJEKTU


# Metryki wykorzystywane do porównania
METRYKI = (
    "accuracy",
    "precision",
    "recall",
    "f1"
)

NAZWY_METRYK = (
    "Dokładność",
    "Precyzja",
    "Czułość",
    "F1"
)


def porownaj_modele(nazwa_zbioru):
    """
    Porównuje modele ocenione na tym samym zbiorze.
    Zapisuje tabelę CSV, raport JSON i wykres PNG.
    """

    # Katalog wyników wybranego zbioru
    katalog = (
        KATALOG_PROJEKTU
        / "wyniki"
        / nazwa_zbioru
    )

    if not katalog.is_dir():
        raise ValueError(
            "Nie znaleziono zapisanych wyników dla zbioru."
        )

    rekordy = []
    pominiete = 0

    # Wyszukanie raportów wykonanych testów
    for plik in sorted(
        katalog.glob("test_*/raport.json")
    ):
        try:
            # Odczyt raportu testowania
            with plik.open(
                "r", encoding="utf-8"
            ) as uchwyt:
                raport = json.load(uchwyt)

            # Pominięcie raportów innych zbiorów
            if raport.get("zbior") != nazwa_zbioru:
                pominiete += 1
                continue

            podpis = raport.get("identyfikator_testu")
            model = raport.get("model")

            # Sprawdzenie wymaganych danych
            if (
                not podpis
                or not model
                or any(
                    klucz not in raport
                    for klucz in METRYKI
                )
            ):
                pominiete += 1
                continue

            # Informacje o użytym wariancie danych
            informacje = (
                raport.get("informacje_treningu") or {}
            )

            # Dodanie wyników modelu do porównania
            rekordy.append({
                "model": str(model),
                "wariant": informacje.get(
                    "wariant",
                    "Nieznany (starszy trening)"
                ),
                "metoda_augmentacji": informacje.get(
                    "metoda_augmentacji",
                    "Nieznana"
                ),
                "model_poczatkowy": informacje.get(
                    "model_poczatkowy",
                    "Nieznany"
                ),
                "test": podpis,
                "liczba_obrazow": int(
                    raport["liczba_obrazow"]
                ),
                **{
                    klucz: float(raport[klucz])
                    for klucz in METRYKI
                },
                "sciezka_raportu": str(plik)
            })

        except (
            ValueError,
            KeyError,
            TypeError,
            OSError
        ):
            pominiete += 1

    # Grupowanie wyników według zbioru testowego
    grupy = {}

    for rekord in rekordy:
        grupy.setdefault(
            rekord["test"], []
        ).append(rekord)

    if not grupy:
        raise ValueError(
            "Nie znaleziono zgodnych raportów testowania. "
            "Przetestuj co najmniej dwa modele."
        )

    # Wybranie największej grupy zgodnych testów
    grupa = max(
        grupy.values(),
        key=lambda elementy: len({
            rekord["model"]
            for rekord in elementy
        })
    )

    # Pozostawienie najnowszego testu każdego modelu
    unikalne = {}

    for rekord in grupa:
        unikalne[rekord["model"]] = rekord

    # Sortowanie modeli według wyniku F1
    porownanie = sorted(
        unikalne.values(),
        key=lambda rekord: rekord["f1"],
        reverse=True
    )

    if len(porownanie) < 2:
        raise ValueError(
            "Porównanie wymaga co najmniej dwóch "
            "różnych modeli testowanych na tych "
            "samych obrazach."
        )

    # Utworzenie unikalnego katalogu raportu
    identyfikator = (
        datetime.now().strftime("%Y%m%d_%H%M%S")
        + "_" + uuid4().hex[:6]
    )

    katalog_raportu = (
        katalog / f"porownanie_{identyfikator}"
    )

    katalog_raportu.mkdir(
        parents=True,
        exist_ok=False
    )

    # Zapis tabeli porównawczej do CSV
    sciezka_csv = (
        katalog_raportu / "porownanie.csv"
    )

    kolumny = [
        "model",
        "wariant",
        "metoda_augmentacji",
        "model_poczatkowy",
        "liczba_obrazow",
        *METRYKI,
        "sciezka_raportu"
    ]

    with sciezka_csv.open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as uchwyt:

        zapis = csv.DictWriter(
            uchwyt,
            fieldnames=kolumny,
            extrasaction="ignore"
        )

        zapis.writeheader()
        zapis.writerows(porownanie)

    # Przygotowanie wykresu porównawczego
    fig, ax = plt.subplots(
        figsize=(
            max(10, len(porownanie) * 2.1),
            6
        )
    )

    # Pozycje modeli na osi X
    pozycje = np.arange(len(porownanie))
    szerokosc = 0.19

    # Rysowanie czterech metryk dla każdego modelu
    for numer, (klucz, etykieta) in enumerate(
        zip(METRYKI, NAZWY_METRYK)
    ):
        ax.bar(
            pozycje + (numer - 1.5) * szerokosc,
            [
                rekord[klucz] * 100
                for rekord in porownanie
            ],
            width=szerokosc,
            label=etykieta
        )

    # Nazwy wariantów i identyfikatory treningów
    etykiety = [
        (
            f"{rekord['wariant']}\n"
            f"{Path(rekord['model']).parent.parent.name}"
        )
        for rekord in porownanie
    ]

    ax.set_xticks(pozycje)
    ax.set_xticklabels(
        etykiety,
        rotation=12,
        ha="right"
    )

    # Opisy i formatowanie wykresu
    ax.set_ylim(0, 105)
    ax.set_ylabel("Wartość metryki [%]")
    ax.set_title(
        "Porównanie modeli YOLO "
        "na tym samym zbiorze testowym"
    )

    ax.legend()
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)

    fig.tight_layout()

    # Zapis wykresu do pliku PNG
    sciezka_wykresu = (
        katalog_raportu / "porownanie_metryk.png"
    )

    fig.savefig(
        sciezka_wykresu,
        dpi=170,
        bbox_inches="tight"
    )

    plt.close(fig)

    # Przygotowanie raportu zbiorczego
    wynik = {
        "zbior": nazwa_zbioru,
        "identyfikator_testu": grupa[0]["test"],
        "liczba_obrazow_testowych": grupa[0]["liczba_obrazow"],
        "liczba_pominietych_raportow": pominiete,
        "modele": porownanie,
        "najlepszy_f1": porownanie[0]["model"],
        "katalog_raportu": str(katalog_raportu),
        "sciezka_csv": str(sciezka_csv),
        "sciezka_wykresu": str(sciezka_wykresu)
    }

    # Zapis raportu JSON
    with (
        katalog_raportu / "raport.json"
    ).open("w", encoding="utf-8") as uchwyt:

        json.dump(
            wynik,
            uchwyt,
            ensure_ascii=False,
            indent=4
        )

    # Zwrócenie wyników do interfejsu
    return wynik
