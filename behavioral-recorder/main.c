#include "recorder.h"
#include <stdio.h>
#include <string.h>
#include <time.h>

static bool run_game_loop(long frames) {
    py_push(py_getglobal(py_name("game_loop")));
    py_pushnil();
    py_newint(py_pushtmp(), frames);
    return py_vectorcall(1, 0);
}

static double ms_per_frame(clock_t t0, clock_t t1, long frame_count) {
    double elapsed_sec = (double)(t1 - t0) / (double)CLOCKS_PER_SEC;
    return (elapsed_sec * 1000.0) / (double)frame_count;
}

static const char* GAME_SCRIPT =
"import recorder\n"
"\n"
"sim_frame = 0\n"
"\n"
"class Player:\n"
"    def __init__(self):\n"
"        self.x = 0.0\n"
"        self.y = 0.0\n"
"        self.hp = 100\n"
"        self.zone = 0\n"
"        self.last_phase = -1\n"
"\n"
"    def update(self, delta):\n"
"        global sim_frame\n"
"        f = sim_frame\n"
"        phase = min(2, f // 167)\n"
"        self.zone = phase\n"
"        if phase != self.last_phase:\n"
"            self.last_phase = phase\n"
"            if phase == 0:\n"
"                self.x = 0.0\n"
"                self.y = 0.0\n"
"            elif phase == 1:\n"
"                self.x = 72.0\n"
"                self.y = 38.0\n"
"            else:\n"
"                self.x = 125.0\n"
"                self.y = 95.0\n"
"            self.hp = 100\n"
"        if phase == 0:\n"
"            self.x += 2.0\n"
"            self.y += 0.5\n"
"            if self.hp > 0 and self.x > 38 and self.x < 48 and self.y > 8 and self.y < 14:\n"
"                self.hp = 0\n"
"                self.x = 42.0 + float(f % 5)\n"
"                self.y = 10.0 + float(f % 3)\n"
"        elif phase == 1:\n"
"            self.x += 2.0\n"
"            self.y += 1.62\n"
"            if self.hp > 0 and self.x > 124 and self.x < 136 and self.y > 80 and self.y < 90:\n"
"                self.hp = 0\n"
"                self.x = 130.0 + float(f % 5)\n"
"                self.y = 85.0 + float(f % 3)\n"
"        else:\n"
"            self.x += 1.8\n"
"            self.y += 2.2\n"
"            if self.hp > 0 and self.x > 166 and self.x < 175 and self.y > 146 and self.y < 155:\n"
"                self.hp = 0\n"
"                self.x = 170.0 + float(f % 5)\n"
"                self.y = 150.0 + float(f % 3)\n"
"        recorder.sample(self)\n"
"        if self.hp <= 0:\n"
"            self.hp = 100\n"
"            if phase == 0:\n"
"                self.x = 0.0\n"
"                self.y = 0.0\n"
"            elif phase == 1:\n"
"                self.x = 72.0\n"
"                self.y = 38.0\n"
"            else:\n"
"                self.x = 125.0\n"
"                self.y = 95.0\n"
"\n"
"player = Player()\n"
"\n"
"def game_loop(frames):\n"
"    global sim_frame\n"
"    for i in range(frames):\n"
"        sim_frame = i\n"
"        player.update(0.016)\n";

int main() {
    py_initialize();

    // 1. init recorder
    RecorderBuffer buf;
    recorder_init(&buf);
    buf.silent_mode = false;
    recorder_install_trace(&buf);
    recorder_register_module(&buf);

    // 2. run game script
    printf("=== Running game simulation (500 frames) ===\n\n");
    bool ok = py_exec(GAME_SCRIPT, "game.py", EXEC_MODE, NULL);
    if(!ok) { py_printexc(); goto done; }

    // 3. call game_loop(500)
    py_push(py_getglobal(py_name("game_loop")));
    py_pushnil();
    py_newint(py_pushtmp(), 500);
    ok = py_vectorcall(1, 0);
    if(!ok) { py_printexc(); goto done; }

    /* Persist events for CPython (recorder is not a CPython extension). */
    recorder_write_events_json(&buf, "events.json");

    // 4. print results
    recorder_print_events(&buf);
    recorder_print_heatmap(&buf, 200, 200);

    {
        const long bench_frames = 10000;
        clock_t t0, t1;
        double with_ms_1, with_ms_2, without_ms, with_avg, overhead_ms, overhead_us;

        memset(&buf, 0, sizeof(buf));
        buf.silent_mode = true;
        t0 = clock();
        if(!run_game_loop(bench_frames)) {
            py_printexc();
            goto done;
        }
        t1 = clock();
        with_ms_1 = ms_per_frame(t0, t1, bench_frames);

        memset(&buf, 0, sizeof(buf));
        buf.silent_mode = true;
        py_setvmctx(NULL);
        t0 = clock();
        if(!run_game_loop(bench_frames)) {
            py_printexc();
            goto done;
        }
        t1 = clock();
        without_ms = ms_per_frame(t0, t1, bench_frames);

        memset(&buf, 0, sizeof(buf));
        buf.silent_mode = true;
        recorder_install_trace(&buf);
        t0 = clock();
        if(!run_game_loop(bench_frames)) {
            py_printexc();
            goto done;
        }
        t1 = clock();
        with_ms_2 = ms_per_frame(t0, t1, bench_frames);

        with_avg = (with_ms_1 + with_ms_2) * 0.5;
        overhead_ms = with_avg - without_ms;
        overhead_us = overhead_ms * 1000.0;

        printf("\n=== Overhead Benchmark (10000 frames each) ===\n");
        printf("  With recorder:     %.2fms per frame\n", with_avg);
        printf("  Without recorder:  %.2fms per frame\n", without_ms);
        printf("  Overhead:          %.2f microseconds per frame\n", overhead_us);
    }

done:
    buf.silent_mode = false;
    py_finalize();
    return 0;
}