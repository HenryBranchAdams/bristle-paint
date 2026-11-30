// Passive records of a single brush stroke. The volume unit is shared with the paint ledger.
enum class TransferKind : int32_t { pickup, tip, flank, peeling_sheet, between_hairs, foot, pressed_belly, blend };
struct TransferEvent {
    double ms, volume, donor;
    int32_t x, y, first_hair, second_hair, kind, contact;
};
static_assert(sizeof(TransferEvent) == 48, "unexpected transfer record layout");
using TransferSink = void (*)(const TransferEvent *, int);

struct StrokeTrace {
    TransferSink sink;
    int x0, y0, x1, y1;
    double ms = 0;
    int count = 0;
    TransferEvent buffer[1024];
    void flush() {
        if (count) {
            sink(buffer, count);
            count = 0;
        }
    }
    void record(TransferKind kind, int x, int y, int first, int second, int contact,
                double volume, double donor) {
        if (volume <= 0 || x < x0 || y < y0 || x >= x1 || y >= y1)
            return;
        buffer[count++] = {ms, volume, donor, x, y, first, second, int32_t(kind), contact};
        if (count == 1024)
            flush();
    }
};
