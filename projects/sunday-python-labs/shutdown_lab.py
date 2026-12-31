import signal, time
stop_requested = False

def request_stop(signum, frame):
    global stop_requested
    stop_requested = True

def run():
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    print('ready', flush=True)
    completed = 0
    while not stop_requested:
        # Synthetic bounded work; no queue or external side effect.
        time.sleep(0.2)
        completed += 1
    print(f'stopped after {completed} synthetic steps', flush=True)

if __name__ == '__main__':
    run()
