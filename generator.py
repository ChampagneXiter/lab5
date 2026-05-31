import csv
import random
import os

# ============================================================
# Данные для генерации
# ============================================================
BREEDS = [
    "Labrador", "German Shepherd", "Bulldog", "Poodle",
    "Beagle", "Rottweiler", "Yorkshire Terrier", "Boxer",
    "Dachshund", "Siberian Husky", "Doberman", "Chihuahua",
    "Great Dane", "Shih Tzu", "Akita", "Maltese",
    "Border Collie", "Cocker Spaniel", "Pomeranian", "Samoyed"
]

VARIETIES = [
    "Standard", "Miniature", "Toy", "Giant",
    "Working", "Show", "Sport", "Companion"
]

ACHIEVEMENTS = [
    "Best in Show", "Best of Breed", "Best of Group",
    "Reserve Best in Show", "Award of Merit",
    "Champion", "Grand Champion", "Supreme Champion",
    "Obedience Trial Champion", "Agility Champion"
]

EXHIBITIONS = [
    "Westminster Dog Show", "Crufts", "Eukanuba",
    "World Dog Show", "National Dog Show",
    "AKC National Championship", "Royal Melbourne",
    "Prague Winner", "Paris Winner", "Moscow Winner"
]

COUNTRIES = [
    "USA", "UK", "Germany", "France",
    "Russia", "Japan", "Australia", "Canada"
]


def generate(output_path: str,
             target_size_gb: float = 1.0,
             chunk_size: int = 10000,
             callback=None):
    """
    Генерирует CSV файл с данными о породах собак.
    output_path   — путь к файлу
    target_size_gb — целевой размер в ГБ
    chunk_size    — строк за один проход (контроль памяти)
    callback      — функция(bytes_written, total_bytes) для прогресса
    """
    target_bytes = int(target_size_gb * 1024 ** 3)
    header = [
        "dog_id", "breed", "variety", "achievement",
        "exhibition", "country", "score", "year"
    ]

    written = 0
    dog_id  = 1

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)

        while written < target_bytes:
            rows = []
            for _ in range(chunk_size):
                row = [
                    dog_id,
                    random.choice(BREEDS),
                    random.choice(VARIETIES),
                    random.choice(ACHIEVEMENTS),
                    random.choice(EXHIBITIONS),
                    random.choice(COUNTRIES),
                    round(random.uniform(0, 100), 2),
                    random.randint(2000, 2024)
                ]
                rows.append(row)
                dog_id += 1

            writer.writerows(rows)
            f.flush()
            written = os.path.getsize(output_path)

            if callback:
                callback(written, target_bytes)

    return output_path


if __name__ == "__main__":
    def progress(done, total):
        pct = done / total * 100
        print(f"\r  Генерация: {pct:.1f}%  "
              f"({done/1024**3:.3f} / {total/1024**3:.1f} ГБ)",
              end="", flush=True)

    print("Генерация файла data.csv ...")
    os.makedirs("data", exist_ok=True)
    generate("data/data.csv", target_size_gb=1.0,
             callback=progress)
    print("\nГотово!")