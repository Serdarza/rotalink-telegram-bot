"""Her saat: viral alarmı + saati gelen paylaşımlar."""
import traceback

import insights
import queue_pub
import studio
from common import load_state, now_tr, save_state

if __name__ == "__main__":
    st = load_state()
    try:
        studio.import_outbox(st)
    except Exception:
        traceback.print_exc()
    try:
        queue_pub.publish_due(st)
    except Exception:
        traceback.print_exc()
    if 7 <= now_tr().hour <= 23:  # gece rahatsız etme
        try:
            insights.check_viral(st, quiet=True)
        except Exception:
            traceback.print_exc()
    save_state(st)
