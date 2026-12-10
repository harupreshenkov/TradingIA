// At most one tick awaiting acknowledgement from the offscreen document.
let timer;
let busy = false;
self.onmessage = ({data}) => {
  if (data === "ready") {
    busy = false;
    return;
  }
  clearInterval(timer);
  timer = setInterval(() => {
    if (!busy) {
      busy = true;
      self.postMessage("frame");
    }
  }, data);
};
