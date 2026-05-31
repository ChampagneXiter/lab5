// ============================================================
// Внешняя сортировка на C++
// Компиляция (DLL):
//   g++ -shared -fPIC -O2 -o external_sort.dll external_sort.cpp
// Компиляция (EXE):
//   g++ -O2 -o external_sort.exe external_sort.cpp
// ============================================================

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <vector>
#include <string>
#include <algorithm>
#include <queue>
#include <fstream>
#include <sstream>
#include <chrono>

// ── Константы ────────────────────────────────────────────
static const int MAX_COLS    = 8;
static const int MAX_LINE    = 1024;

// Индексы полей
enum FieldIndex {
    F_DOG_ID      = 0,
    F_BREED       = 1,
    F_VARIETY     = 2,
    F_ACHIEVEMENT = 3,
    F_EXHIBITION  = 4,
    F_COUNTRY     = 5,
    F_SCORE       = 6,
    F_YEAR        = 7
};

// ── Структура строки ─────────────────────────────────────
struct Row {
    std::string fields[MAX_COLS];

    std::string get_key(int key_idx) const {
        if (key_idx < 0 || key_idx >= MAX_COLS) return "";
        return fields[key_idx];
    }
};

// ── Парсинг CSV строки ───────────────────────────────────
static bool parse_row(const std::string& line, Row& row) {
    int col = 0;
    std::string token;
    for (char c : line) {
        if (c == ',') {
            if (col < MAX_COLS)
                row.fields[col++] = token;
            token.clear();
        } else {
            token += c;
        }
    }
    if (col < MAX_COLS)
        row.fields[col] = token;
    return col > 0;
}

// ── Компаратор ───────────────────────────────────────────
static int g_key_idx = F_BREED;

static bool row_less(const Row& a, const Row& b) {
    const std::string& ka = a.fields[g_key_idx];
    const std::string& kb = b.fields[g_key_idx];

    // Числовые поля
    if (g_key_idx == F_DOG_ID ||
        g_key_idx == F_YEAR   ||
        g_key_idx == F_SCORE) {
        double da = atof(ka.c_str());
        double db = atof(kb.c_str());
        return da < db;
    }
    return ka < kb;
}

// ── Запись строки CSV ────────────────────────────────────
static void write_row(FILE* f, const Row& row) {
    for (int i = 0; i < MAX_COLS; i++) {
        fputs(row.fields[i].c_str(), f);
        if (i < MAX_COLS - 1) fputc(',', f);
    }
    fputc('\n', f);
}

// ── Глобальные переменные для прогресса ─────────────────
static volatile int  g_chunks_done  = 0;
static volatile long g_rows_merged  = 0;
static double        g_split_time   = 0.0;
static double        g_merge_time   = 0.0;
static double        g_total_time   = 0.0;

// ── Фаза разбиения ───────────────────────────────────────
static std::vector<std::string>
split_phase(const char* input_path,
            long long   max_mem_bytes,
            const char* tmp_dir)
{
    auto t0 = std::chrono::steady_clock::now();

    std::vector<std::string> tmp_files;
    std::vector<Row> chunk;
    chunk.reserve(100000);

    long long chunk_bytes = 0;
    int       file_idx    = 0;

    FILE* fin = fopen(input_path, "r");
    if (!fin) return tmp_files;

    char line_buf[MAX_LINE];
    // Пропускаем заголовок
    fgets(line_buf, MAX_LINE, fin);

    while (fgets(line_buf, MAX_LINE, fin)) {
        // Убираем \n
        int len = strlen(line_buf);
        if (len > 0 && line_buf[len-1] == '\n')
            line_buf[len-1] = '\0';

        Row row;
        if (!parse_row(std::string(line_buf), row))
            continue;

        chunk.push_back(row);
        chunk_bytes += len;

        if (chunk_bytes >= max_mem_bytes) {
            // Сортируем чанк
            std::sort(chunk.begin(), chunk.end(), row_less);

            // Пишем во временный файл
            char tmp_path[512];
            snprintf(tmp_path, sizeof(tmp_path),
                     "%s/chunk_%d.csv", tmp_dir, file_idx);

            FILE* tf = fopen(tmp_path, "w");
            if (tf) {
                for (const auto& r : chunk)
                    write_row(tf, r);
                fclose(tf);
            }

            tmp_files.push_back(std::string(tmp_path));
            file_idx++;
            chunk.clear();
            chunk_bytes = 0;
            g_chunks_done = file_idx;
        }
    }

    // Последний чанк
    if (!chunk.empty()) {
        std::sort(chunk.begin(), chunk.end(), row_less);
        char tmp_path[512];
        snprintf(tmp_path, sizeof(tmp_path),
                 "%s/chunk_%d.csv", tmp_dir, file_idx);
        FILE* tf = fopen(tmp_path, "w");
        if (tf) {
            for (const auto& r : chunk)
                write_row(tf, r);
            fclose(tf);
        }
        tmp_files.push_back(std::string(tmp_path));
        g_chunks_done = (int)tmp_files.size();
    }

    fclose(fin);

    auto t1 = std::chrono::steady_clock::now();
    g_split_time = std::chrono::duration<double>(t1 - t0).count();

    return tmp_files;
}

// ── Фаза слияния (K-way merge) ───────────────────────────
struct HeapItem {
    std::string key;
    Row         row;
    int         file_idx;

    bool operator>(const HeapItem& o) const {
        return key > o.key;
    }
};

static void merge_phase(
    const std::vector<std::string>& tmp_files,
    const char* output_path)
{
    auto t0 = std::chrono::steady_clock::now();

    int n = (int)tmp_files.size();
    std::vector<FILE*> handles(n, nullptr);
    for (int i = 0; i < n; i++)
        handles[i] = fopen(tmp_files[i].c_str(), "r");

    // Минимальная куча
    std::priority_queue<HeapItem,
                        std::vector<HeapItem>,
                        std::greater<HeapItem>> heap;

    char line_buf[MAX_LINE];
    for (int i = 0; i < n; i++) {
        if (!handles[i]) continue;
        if (fgets(line_buf, MAX_LINE, handles[i])) {
            int len = strlen(line_buf);
            if (len > 0 && line_buf[len-1] == '\n')
                line_buf[len-1] = '\0';
            Row row;
            if (parse_row(std::string(line_buf), row)) {
                HeapItem item;
                item.key      = row.fields[g_key_idx];
                item.row      = row;
                item.file_idx = i;
                heap.push(item);
            }
        }
    }

    FILE* fout = fopen(output_path, "w");
    if (fout) {
        // Заголовок
        fputs("dog_id,breed,variety,achievement,"
              "exhibition,country,score,year\n", fout);
    }

    long rows_written = 0;

    while (!heap.empty() && fout) {
        HeapItem top = heap.top();
        heap.pop();

        write_row(fout, top.row);
        rows_written++;
        g_rows_merged = rows_written;

        int i = top.file_idx;
        if (handles[i] &&
            fgets(line_buf, MAX_LINE, handles[i])) {
            int len = strlen(line_buf);
            if (len > 0 && line_buf[len-1] == '\n')
                line_buf[len-1] = '\0';
            Row row;
            if (parse_row(std::string(line_buf), row)) {
                HeapItem item;
                item.key      = row.fields[g_key_idx];
                item.row      = row;
                item.file_idx = i;
                heap.push(item);
            }
        }
    }

    if (fout) fclose(fout);
    for (int i = 0; i < n; i++)
        if (handles[i]) fclose(handles[i]);

    // Удаляем временные файлы
    for (const auto& f : tmp_files)
        remove(f.c_str());

    auto t1 = std::chrono::steady_clock::now();
    g_merge_time = std::chrono::duration<double>(t1 - t0).count();
}

// ── Публичный API (extern "C" для DLL) ──────────────────
extern "C" {

// Установить ключ сортировки (0-7)
__declspec(dllexport)
void set_sort_key(int key_idx) {
    if (key_idx >= 0 && key_idx < MAX_COLS)
        g_key_idx = key_idx;
}

// Запустить сортировку
__declspec(dllexport)
int run_sort(const char* input_path,
             const char* output_path,
             const char* tmp_dir,
             double      memory_pct) {
    // Определяем размер файла
    FILE* f = fopen(input_path, "rb");
    if (!f) return -1;
    fseek(f, 0, SEEK_END);
    long long file_size = ftell(f);
    fclose(f);

    long long max_mem = (long long)(file_size * memory_pct);

    auto t0 = std::chrono::steady_clock::now();

    std::vector<std::string> tmp_files =
        split_phase(input_path, max_mem, tmp_dir);

    merge_phase(tmp_files, output_path);

    auto t1 = std::chrono::steady_clock::now();
    g_total_time =
        std::chrono::duration<double>(t1 - t0).count();

    return 0;
}

// Получить статистику
__declspec(dllexport) double get_split_time() { return g_split_time; }
__declspec(dllexport) double get_merge_time() { return g_merge_time; }
__declspec(dllexport) double get_total_time() { return g_total_time; }
__declspec(dllexport) int    get_chunks()      { return g_chunks_done; }
__declspec(dllexport) long   get_rows_merged() { return g_rows_merged; }

} // extern "C"

// ── main() для запуска как EXE ───────────────────────────
#ifndef BUILD_DLL
int main(int argc, char* argv[]) {
    const char* input  = "data/data.csv";
    const char* output = "data/sorted.csv";
    const char* tmpdir = "data/tmp";
    int         key    = F_BREED;

    if (argc > 1) input  = argv[1];
    if (argc > 2) output = argv[2];
    if (argc > 3) key    = atoi(argv[3]);

    // Создаём tmp папку
    #ifdef _WIN32
    system("mkdir data\\tmp 2>nul");
    #else
    system("mkdir -p data/tmp");
    #endif

    set_sort_key(key);
    printf("Сортировка '%s' -> '%s' (ключ=%d)\n",
           input, output, key);

    run_sort(input, output, tmpdir, 0.10);

    printf("Разбиение:  %.2f сек\n", get_split_time());
    printf("Слияние:    %.2f сек\n", get_merge_time());
    printf("Итого:      %.2f сек (%.2f мин)\n",
           get_total_time(), get_total_time() / 60.0);
    printf("Чанков:     %d\n", get_chunks());

    return 0;
}
#endif