// Eight-megapixel paintings can have tens of millions of buried coats.
// Keep pages of the same lifetime together. An ordinary heap scatters
// them between persistent solids and brush arrays and can retain several
// gigabytes of holes after a dry. Each directory page has its own COW
// count. The slab stays alive until the last such page in any fork dies.
struct Depot {
    static constexpr size_t extent = 4u << 20;
    struct Slab {
        std::byte *data;
        bool mapped = false;
        explicit Slab(const std::string &directory) {
#ifdef __linux__
            if (!directory.empty()) {
                // Reserve the space before the first write. A sparse
                // truncate could fault with SIGBUS when the disk fills.
                std::string name = directory + "/bristle-wet-XXXXXX";
                int fd = mkostemp(name.data(), O_CLOEXEC);
                if (fd < 0)
                    throw std::bad_alloc();
                void *map = MAP_FAILED;
                if (!unlink(name.data()) && !posix_fallocate(fd, 0, extent))
                    map = mmap(nullptr, extent, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
                close(fd);
                if (map == MAP_FAILED)
                    throw std::bad_alloc();
                data = static_cast<std::byte *>(map);
                mapped = true;
                return;
            }
            // malloc can retain large holes when it happens to allocate
            // temporary grids and wet pages from the same arena.
            void *map = mmap(nullptr, extent, PROT_READ | PROT_WRITE,
                             MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            if (map == MAP_FAILED)
                throw std::bad_alloc();
            data = static_cast<std::byte *>(map);
#else
            (void)directory;
            data = new std::byte[extent];
#endif
        }
        ~Slab() {
#ifdef __linux__
            munmap(data, extent);
#else
            delete[] data;
#endif
        }
        void cool() const {
#ifdef __linux__
            // MAP_SHARED is essential. This drops resident translations,
            // never the edited contents of the file. The anonymous
            // surface and every active contact stay resident.
            if (mapped)
                madvise(data, extent, MADV_DONTNEED);
#endif
        }
    };
    std::mutex lock;
    std::shared_ptr<Slab> open;
    std::vector<std::weak_ptr<Slab>> closed;
    size_t tail = extent, written = 0, passes = 0;
    std::string directory;
    explicit Depot(const std::string &path = {}) : directory(path) {}
    template<class T>
    std::shared_ptr<T> page() {
        static_assert(sizeof(T) < extent && alignof(T) <= alignof(std::max_align_t));
        std::shared_ptr<Slab> slab;
        T *address;
        {
            std::lock_guard<std::mutex> guard(lock);
            size_t offset = (tail + alignof(T) - 1) & ~(alignof(T) - 1);
            if (offset + sizeof(T) > extent) {
                if (open && !directory.empty())
                    closed.push_back(open);
                open = std::make_shared<Slab>(directory);
                offset = 0;
            }
            slab = open;
            address = reinterpret_cast<T *>(slab->data + offset);
            tail = offset + sizeof(T);
            written += sizeof(T);
        }
        // Do not use an aliasing shared_ptr here. Two different pages
        // on the same slab must not detach one another on a write.
        return std::shared_ptr<T>(new (address) T(), [slab](T *p) { p->~T(); });
    }
    size_t reserved() {
        if (directory.empty())
            return 0;
        std::lock_guard<std::mutex> guard(lock);
        size_t count = open ? 1 : 0;
        for (auto &handle : closed)
            count += !handle.expired();
        return count * extent;
    }
    void cool(bool force = false) {
        if (directory.empty())
            return;
        std::lock_guard<std::mutex> guard(lock);
        // A sequence of small edits can revisit many old layers while
        // allocating hardly any new ones. Limit either sort of burst.
        if (!force && written < 16 * extent && ++passes < 32)
            return;
        size_t keep = 0;
        for (auto &handle : closed) {
            if (auto slab = handle.lock()) {
                slab->cool();
                closed[keep++] = slab;
            }
        }
        closed.resize(keep);
        if (open)
            open->cool();
        written = passes = 0;
    }
};
