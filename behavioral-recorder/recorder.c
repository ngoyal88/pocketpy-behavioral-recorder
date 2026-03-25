#include "recorder.h"
#include <stdio.h>
#include <string.h>
#include <math.h>

/* Forward declarations for static helpers and Python bindings. */
static void push_event(RecorderBuffer* buf, EventType type, float x, float y, int hp);
static bool py_recorder_sample(int argc, py_StackRef argv);
static bool py_get_events(int argc, py_StackRef argv);

/**
 * Zero-initializes the ring buffer and per-frame state.
 */
void recorder_init(RecorderBuffer* buf) {
    memset(buf, 0, sizeof(RecorderBuffer));
}

/**
 * Appends one event to the fixed-size ring, overwriting the oldest slot when full.
 */
static void push_event(RecorderBuffer* buf, EventType type,
                       float x, float y, int hp) {
    GameEvent evt;
    evt.type      = type;
    evt.x         = x;
    evt.y         = y;
    evt.hp        = hp;
    evt.frame_num = buf->frame_num;

    buf->events[buf->head % RING_BUFFER_SIZE] = evt;
    buf->head++;
    if(buf->count < RING_BUFFER_SIZE) buf->count++;
}

/**
 * Stores the recorder state pointer on the VM so C bindings can retrieve it without globals.
 */
void recorder_install_trace(RecorderBuffer* buf) {
    py_setvmctx(buf);
}

/**
 * Python: recorder.sample(player) — reads x, y, hp via getattr, updates ring buffer, prints events.
 * Expects exactly one argument (the game object, e.g. self). Returns None on success.
 */
static bool py_recorder_sample(int argc, py_StackRef argv) {
    PY_CHECK_ARGC(1);

    RecorderBuffer* buf = (RecorderBuffer*)py_getvmctx();
    if(!buf) {
        /* VM context cleared (e.g. overhead benchmark); skip recording without failing Python. */
        py_newnone(py_retval());
        return true;
    }

    py_Ref self = py_arg(0);
    buf->frame_num++;

    if(!py_getattr(self, py_name("x"))) return false;
    float x;
    if(!py_castfloat32(py_retval(), &x)) return false;

    if(!py_getattr(self, py_name("y"))) return false;
    float y;
    if(!py_castfloat32(py_retval(), &y)) return false;

    if(!py_getattr(self, py_name("hp"))) return false;
    py_i64 hp64;
    if(!py_castint(py_retval(), &hp64)) return false;
    int hp = (int)hp64;

    if(hp <= 0) {
        push_event(buf, EVT_DEATH, x, y, hp);
        if(!buf->silent_mode) {
            printf("[RECORDER] DEATH @ (%.1f, %.1f) frame=%ld\n",
                   x, y, buf->frame_num);
        }
        py_newnone(py_retval());
        return true;
    }

    float dx = fabsf(x - buf->last_x);
    float dy = fabsf(y - buf->last_y);
    if(dx < 2.0f && dy < 2.0f) {
        buf->stuck_frames++;
        if(buf->stuck_frames == 180) {
            push_event(buf, EVT_STUCK, x, y, hp);
            if(!buf->silent_mode) {
                printf("[RECORDER] STUCK @ (%.1f, %.1f) for 180 frames\n", x, y);
            }
        }
    } else {
        buf->stuck_frames = 0;
    }

    buf->last_x = x;
    buf->last_y = y;

    py_newnone(py_retval());
    return true;
}

/**
 * Python: recorder.get_events() — copies buffered events into a list of dicts for summarizer.py.
 */
static bool py_get_events(int argc, py_StackRef argv) {
    PY_CHECK_ARGC(0);

    RecorderBuffer* buf = (RecorderBuffer*)py_getvmctx();
    py_newlist(py_retval());
    if(!buf) return true;

    int start = buf->count < RING_BUFFER_SIZE
                    ? 0
                    : buf->head - RING_BUFFER_SIZE;

    for(int i = 0; i < buf->count; i++) {
        GameEvent* e = &buf->events[(start + i) % RING_BUFFER_SIZE];

        py_Ref item = py_list_emplace(py_retval());
        py_newdict(item);

        py_Ref tmp = py_pushtmp();
        const char* type_str = e->type == EVT_DEATH ? "DEATH"
                             : e->type == EVT_STUCK ? "STUCK" : "IDLE";
        py_newstr(tmp, type_str);
        py_dict_setitem_by_str(item, "type", tmp);

        py_newfloat(tmp, e->x);
        py_dict_setitem_by_str(item, "x", tmp);

        py_newfloat(tmp, e->y);
        py_dict_setitem_by_str(item, "y", tmp);

        py_newint(tmp, e->hp);
        py_dict_setitem_by_str(item, "hp", tmp);

        py_newint(tmp, e->frame_num);
        py_dict_setitem_by_str(item, "frame", tmp);

        py_pop();
    }
    return true;
}

/**
 * Registers the native recorder module with sample() and get_events().
 */
void recorder_register_module(RecorderBuffer* buf) {
    (void)buf;
    py_GlobalRef mod = py_newmodule("recorder");
    py_bindfunc(mod, "sample", py_recorder_sample);
    py_bindfunc(mod, "get_events", py_get_events);
}

/**
 * Prints all retained events in chronological order to the terminal.
 */
void recorder_print_events(RecorderBuffer* buf) {
    printf("\n=== Captured Events (%d total) ===\n", buf->count);
    int start = buf->count < RING_BUFFER_SIZE
                    ? 0
                    : buf->head - RING_BUFFER_SIZE;
    for(int i = 0; i < buf->count; i++) {
        GameEvent* e = &buf->events[(start + i) % RING_BUFFER_SIZE];
        const char* t = e->type == EVT_DEATH ? "DEATH"
                      : e->type == EVT_STUCK ? "STUCK" : "IDLE";
        printf("  [%s] x=%.1f y=%.1f hp=%d frame=%ld\n",
               t, e->x, e->y, e->hp, e->frame_num);
    }
}

/**
 * Builds a coarse ASCII heatmap of death counts over the world bounds.
 */
void recorder_print_heatmap(RecorderBuffer* buf, int world_w, int world_h) {
    #define COLS 16
    #define ROWS 16
    int grid[ROWS][COLS];
    memset(grid, 0, sizeof(grid));

    int start = buf->count < RING_BUFFER_SIZE
                    ? 0
                    : buf->head - RING_BUFFER_SIZE;

    for(int i = 0; i < buf->count; i++) {
        GameEvent* e = &buf->events[(start + i) % RING_BUFFER_SIZE];
        if(e->type != EVT_DEATH) continue;
        int col = (int)(e->x / world_w * COLS);
        int row = (int)(e->y / world_h * ROWS);
        if(col < 0) col = 0;
        if(col >= COLS) col = COLS - 1;
        if(row < 0) row = 0;
        if(row >= ROWS) row = ROWS - 1;
        grid[row][col]++;
    }

    printf("\n=== Death Heatmap (%dx%d grid) ===\n", COLS, ROWS);
    printf("  ");
    for(int c = 0; c < COLS; c++) printf("%d", c % 10);
    printf("\n");
    for(int r = 0; r < ROWS; r++) {
        printf("%2d ", r);
        for(int c = 0; c < COLS; c++) {
            int n = grid[r][c];
            printf("%c", n == 0 ? '.' : n <= 2 ? '+' : '#');
        }
        printf("\n");
    }
    #undef COLS
    #undef ROWS
}

/**
 * Writes every buffered event to path as a JSON array of objects (type, x, y, hp, frame).
 * Uses fprintf only so the file can be consumed by CPython without the pocketpy module.
 */
void recorder_write_events_json(const RecorderBuffer* buf, const char* path) {
    FILE* fp = fopen(path, "wb");
    if(!fp) {
        perror("recorder_write_events_json");
        return;
    }

    fprintf(fp, "[");
    int start = buf->count < RING_BUFFER_SIZE
                    ? 0
                    : buf->head - RING_BUFFER_SIZE;

    for(int i = 0; i < buf->count; i++) {
        const GameEvent* e = &buf->events[(start + i) % RING_BUFFER_SIZE];
        const char* t = e->type == EVT_DEATH ? "DEATH"
                      : e->type == EVT_STUCK ? "STUCK" : "IDLE";
        if(i > 0) fprintf(fp, ",");
        fprintf(fp,
                "\n  {\"type\":\"%s\",\"x\":%.6g,\"y\":%.6g,\"hp\":%d,\"frame\":%ld}",
                t, (double)e->x, (double)e->y, e->hp, e->frame_num);
    }
    fprintf(fp, "\n]\n");
    fclose(fp);
}
