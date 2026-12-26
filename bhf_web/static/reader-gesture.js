/* Framework-free reader gesture tracking: separates taps from scrolls. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.BHFReaderGesture = Object.freeze(api);
  }
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  const DEFAULT_MOVE_TOLERANCE_PX = 12;
  const DEFAULT_LONG_PRESS_MS = 650;

  function createGestureTracker(options = {}) {
    const moveTolerancePx = Number.isFinite(Number(options.moveTolerancePx))
      ? Number(options.moveTolerancePx)
      : DEFAULT_MOVE_TOLERANCE_PX;
    const longPressMs = Number.isFinite(Number(options.longPressMs))
      ? Number(options.longPressMs)
      : DEFAULT_LONG_PRESS_MS;
    const now = typeof options.now === "function" ? options.now : () => Date.now();
    const schedule = typeof options.schedule === "function"
      ? options.schedule
      : (callback) => setTimeout(callback, 0);
    const activePointers = new Set();
    let gesture = null;

    function updateMovement(current, event) {
      const deltaX = Number(event?.clientX || 0) - current.x;
      const deltaY = Number(event?.clientY || 0) - current.y;
      if (Math.hypot(deltaX, deltaY) > moveTolerancePx) {
        current.moved = true;
      }
    }

    function scheduleClear(current) {
      schedule(() => {
        if (gesture === current) {
          gesture = null;
        }
      });
    }

    function pointerDown(event) {
      if (!event) return;
      if (event.pointerType === "mouse" && event.button !== 0) {
        return;
      }
      const pointerId = event.pointerId ?? 0;
      activePointers.add(pointerId);
      if (activePointers.size > 1) {
        if (gesture) {
          gesture.multiTouch = true;
        }
        return;
      }
      gesture = {
        pointerId,
        x: Number(event.clientX || 0),
        y: Number(event.clientY || 0),
        time: now(),
        moved: false,
        cancelled: false,
        multiTouch: event.isPrimary === false,
      };
    }

    function pointerMove(event) {
      if (!event || !gesture) return;
      if (gesture.pointerId !== (event.pointerId ?? 0)) return;
      updateMovement(gesture, event);
    }

    function pointerUp(event) {
      if (!event) return;
      const pointerId = event.pointerId ?? 0;
      activePointers.delete(pointerId);
      if (!gesture || gesture.pointerId !== pointerId) return;
      updateMovement(gesture, event);
      // Click dispatches immediately after pointerup in the same task. Clear
      // the gesture afterwards so an abandoned press cannot affect a later tap.
      if (!gesture.cancelled) {
        scheduleClear(gesture);
      }
    }

    function pointerCancel(event) {
      if (!event) return;
      const pointerId = event.pointerId ?? 0;
      activePointers.delete(pointerId);
      if (gesture && gesture.pointerId === pointerId) {
        gesture.cancelled = true;
        scheduleClear(gesture);
        return;
      }
      if (gesture) {
        gesture.multiTouch = true;
      }
    }

    function shouldSuppress(event) {
      if (!event || event.detail === 0) {
        return false;
      }
      const current = gesture;
      if (!current) {
        return false;
      }
      scheduleClear(current);
      if (current.moved || current.cancelled || current.multiTouch) {
        return true;
      }
      return now() - current.time > longPressMs;
    }

    function reset() {
      activePointers.clear();
      gesture = null;
    }

    function snapshot() {
      if (!gesture) return null;
      return {
        pointerId: gesture.pointerId,
        moved: gesture.moved,
        cancelled: gesture.cancelled,
        multiTouch: gesture.multiTouch,
        activePointers: activePointers.size,
      };
    }

    return {
      pointerDown,
      pointerMove,
      pointerUp,
      pointerCancel,
      shouldSuppress,
      reset,
      snapshot,
    };
  }

  const DEFAULT_SCROLL_THRESHOLD_PX = 8;
  const DEFAULT_TOP_THRESHOLD_PX = 16;

  function detectScrollDirection(previous, current, threshold = DEFAULT_SCROLL_THRESHOLD_PX) {
    const previousTop = Number(previous);
    const currentTop = Number(current);
    const thresholdPx = Number.isFinite(Number(threshold)) && Number(threshold) >= 0
      ? Number(threshold)
      : DEFAULT_SCROLL_THRESHOLD_PX;
    if (!Number.isFinite(previousTop) || !Number.isFinite(currentTop)) {
      return "none";
    }
    const delta = currentTop - previousTop;
    if (delta >= thresholdPx && thresholdPx > 0) {
      return "down";
    }
    if (delta <= -thresholdPx && thresholdPx > 0) {
      return "up";
    }
    return "none";
  }

  function createScrollToolbarController(options = {}) {
    const thresholdPx = Number.isFinite(Number(options.thresholdPx))
      ? Math.max(0, Number(options.thresholdPx))
      : DEFAULT_SCROLL_THRESHOLD_PX;
    const topThresholdPx = Number.isFinite(Number(options.topThresholdPx))
      ? Math.max(0, Number(options.topThresholdPx))
      : DEFAULT_TOP_THRESHOLD_PX;
    let anchor = 0;
    let hidden = false;

    function update(scrollTop, state = {}) {
      const current = Math.max(0, Number(scrollTop) || 0);
      if (current <= topThresholdPx) {
        anchor = current;
        hidden = false;
        return hidden;
      }
      if (state.locked) {
        anchor = current;
        hidden = false;
        return hidden;
      }
      const direction = detectScrollDirection(anchor, current, thresholdPx);
      if (direction === "down") {
        hidden = true;
        anchor = current;
      } else if (direction === "up") {
        hidden = false;
        anchor = current;
      }
      return hidden;
    }

    function reset(scrollTop = 0) {
      const current = Number(scrollTop);
      anchor = Number.isFinite(current) && current > 0 ? current : 0;
      hidden = false;
    }

    function isHidden() {
      return hidden;
    }

    function getAnchor() {
      return anchor;
    }

    return {
      update,
      reset,
      isHidden,
      getAnchor,
    };
  }

  return {
    DEFAULT_MOVE_TOLERANCE_PX,
    DEFAULT_LONG_PRESS_MS,
    DEFAULT_SCROLL_THRESHOLD_PX,
    DEFAULT_TOP_THRESHOLD_PX,
    detectScrollDirection,
    createScrollToolbarController,
    createGestureTracker,
  };
});
