import csv
import os
import time
import heapq
import tempfile

# ============================================================
# Внешняя сортировка на Python
# ============================================================

SORT_KEYS = {
    "dog_id":      (0,  int),
    "breed":       (1,  str),
    "variety":     (2,  str),
    "achievement": (3,  str),
    "exhibition":  (4,  str),
    "country":     (5,  str),
    "score":       (6,  float),
    "year":        (7,  int),
}

HEADER = [
    "dog_id", "breed", "variety", "achievement",
    "exhibition", "country", "score", "year"
]


def _get_key_func(key_name: str):
    idx, cast = SORT_KEYS[key_name]
    def key_func(row):
        try:
            return cast(row[idx])
        except (ValueError, IndexError):
            return cast()
    return key_func


def _split_phase(input_path: str,
                 key_name: str,
                 max_memory_bytes: int,
                 tmp_dir: str,
                 callback=None):
    """
    Фаза разбиения: читаем блоками, сортируем в памяти,
    пишем во временные файлы.
    """
    key_func   = _get_key_func(key_name)
    tmp_files  = []
    chunk      = []
    chunk_size = 0
    file_index = 0

    t_start = time.time()

    with open(input_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)  # пропускаем заголовок

        for row in reader:
            line_size = sum(len(x) for x in row) + len(row)
            chunk.append(row)
            chunk_size += line_size

            if chunk_size >= max_memory_bytes:
                chunk.sort(key=key_func)
                tmp_path = os.path.join(
                    tmp_dir, f"chunk_{file_index}.csv")
                with open(tmp_path, "w",
                          newline="", encoding="utf-8") as tf:
                    csv.writer(tf).writerows(chunk)
                tmp_files.append(tmp_path)
                file_index += 1
                chunk      = []
                chunk_size = 0

                if callback:
                    callback("split", file_index)

        # Последний кусок
        if chunk:
            chunk.sort(key=key_func)
            tmp_path = os.path.join(
                tmp_dir, f"chunk_{file_index}.csv")
            with open(tmp_path, "w",
                      newline="", encoding="utf-8") as tf:
                csv.writer(tf).writerows(chunk)
            tmp_files.append(tmp_path)

    t_split = time.time() - t_start
    return tmp_files, t_split


def _merge_phase(tmp_files: list,
                 output_path: str,
                 key_name: str,
                 callback=None):
    """
    Фаза слияния: K-way merge через heapq.
    """
    idx, cast = SORT_KEYS[key_name]
    t_start   = time.time()

    handles = [open(f, "r", encoding="utf-8") for f in tmp_files]
    readers = [csv.reader(h) for h in handles]

    # Инициализируем кучу
    heap = []
    for i, reader in enumerate(readers):
        try:
            row = next(reader)
            key = cast(row[idx]) if row else cast()
            heapq.heappush(heap, (key, i, row))
        except StopIteration:
            pass

    rows_written = 0

    with open(output_path, "w",
              newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(HEADER)

        while heap:
            key, i, row = heapq.heappop(heap)
            writer.writerow(row)
            rows_written += 1

            try:
                next_row = next(readers[i])
                next_key = cast(next_row[idx])
                heapq.heappush(heap, (next_key, i, next_row))
            except StopIteration:
                pass

            if callback and rows_written % 100000 == 0:
                callback("merge", rows_written)

    for h in handles:
        h.close()

    # Удаляем временные файлы
    for f in tmp_files:
        os.remove(f)

    t_merge = time.time() - t_start
    return t_merge


def sort_file(input_path: str,
              output_path: str,
              key_name: str = "breed",
              memory_limit_pct: float = 0.10,
              callback=None):
    """
    Главная функция внешней сортировки.
    memory_limit_pct — доля от размера файла (по умолчанию 10%)
    """
    if key_name not in SORT_KEYS:
        raise ValueError(f"Неверный ключ: {key_name}. "
                         f"Доступны: {list(SORT_KEYS.keys())}")

    file_size    = os.path.getsize(input_path)
    max_mem      = int(file_size * memory_limit_pct)
    tmp_dir      = tempfile.mkdtemp()

    print(f"  Размер файла:    {file_size / 1024**3:.3f} ГБ")
    print(f"  Лимит памяти:    {max_mem / 1024**2:.1f} МБ")
    print(f"  Ключ сортировки: {key_name}")
    print(f"  Временная папка: {tmp_dir}")

    t_total = time.time()

    # Фаза 1: Разбиение
    print("\n  [1/2] Фаза разбиения...")
    tmp_files, t_split = _split_phase(
        input_path, key_name, max_mem, tmp_dir, callback)
    print(f"  Создано чанков: {len(tmp_files)}")
    print(f"  Время разбиения: {t_split:.2f} сек")

    # Фаза 2: Слияние
    print("\n  [2/2] Фаза слияния...")
    t_merge = _merge_phase(
        tmp_files, output_path, key_name, callback)
    print(f"  Время слияния: {t_merge:.2f} сек")

    # Удаляем временную папку
    try:
        os.rmdir(tmp_dir)
    except OSError:
        pass

    t_total = time.time() - t_total
    print(f"\n  Общее время: {t_total:.2f} сек "
          f"({t_total/60:.2f} мин)")

    return {
        "split_time":  round(t_split, 2),
        "merge_time":  round(t_merge, 2),
        "total_time":  round(t_total, 2),
        "chunks":      len(tmp_files),
        "file_size":   file_size,
    }


def verify_sorted(path: str,
                  key_name: str,
                  n_check: int = 1000) -> bool:
    """
    Проверяет первые n_check строк на сортировку.
    """
    idx, cast = SORT_KEYS[key_name]
    prev = None
    count = 0

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)  # заголовок
        for row in reader:
            if count >= n_check:
                break
            try:
                val = cast(row[idx])
            except (ValueError, IndexError):
                continue
            if prev is not None and val < prev:
                return False
            prev = val
            count += 1
    return True


if __name__ == "__main__":
    result = sort_file(
        input_path="data/data.csv",
        output_path="data/sorted.csv",
        key_name="breed"
    )
    print("\nРезультат:", result)
    ok = verify_sorted("data/sorted.csv", "breed")
    print(f"Проверка сортировки: {'✅ OK' if ok else '❌ ОШИБКА'}")