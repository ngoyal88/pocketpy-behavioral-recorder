#pragma once
#include "pocketpy.h"
#include <stdbool.h>

typedef enum {
    EVT_DEATH,
    EVT_STUCK,
    EVT_IDLE
} EventType;

typedef struct {
    EventType type;
    float x;
    float y;
    int   hp;
    long  frame_num;
} GameEvent;

#define RING_BUFFER_SIZE 512

typedef struct {
    GameEvent events[RING_BUFFER_SIZE];
    int       head;
    int       count;
    long      frame_num;
    float     last_x;
    float     last_y;
    int       stuck_frames;
    bool      silent_mode;
} RecorderBuffer;

void recorder_init(RecorderBuffer* buf);
void recorder_register_module(RecorderBuffer* buf);
/** Attaches buf to the VM via py_setvmctx (required before recorder.sample / get_events). */
void recorder_install_trace(RecorderBuffer* buf);
void recorder_print_events(RecorderBuffer* buf);
void recorder_print_heatmap(RecorderBuffer* buf, int world_w, int world_h);
/** Writes buffered events as a JSON array (type, x, y, hp, frame) for CPython tools. */
void recorder_write_events_json(const RecorderBuffer* buf, const char* path);