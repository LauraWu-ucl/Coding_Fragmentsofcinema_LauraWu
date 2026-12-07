// Inference runs in the browser. Camera frames are never uploaded by this app.
export function setupHands({ fragments, controls, clearAnchor, getAnchor, setAnchor }) {
  const button = document.querySelector('#camera-toggle');
  const video = document.querySelector('#webcam');
  const canvas = document.querySelector('#landmarks');
  const ctx = canvas.getContext('2d');
  const panel = document.querySelector('#camera-panel');
  const message = document.querySelector('#hand-status');
  const mode = document.querySelector('#gesture-mode');
  const tracking = document.querySelector('#tracking');
  let detector, stream, active = false, frame, lastVideoTime = -1, lastDetection = 0;
  const connections = [[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],[13,17],[0,17],[17,18],[18,19],[19,20]];
  const distance = (a,b) => Math.hypot(a.x-b.x,a.y-b.y);
  const clamp = (x,a,b) => Math.max(a,Math.min(b,x));
  mode.addEventListener('change', clearAnchor);
  // Mouse takes priority whenever it is being used.
  let mouseBusy = false;
  controls.addEventListener('start', () => { mouseBusy = true; clearAnchor(); });
  controls.addEventListener('end', () => { mouseBusy = false; clearAnchor(); });
  function stop() {
    active = false;
    cancelAnimationFrame(frame);
    stream?.getTracks().forEach(track => track.stop());
    stream = null;
    video.srcObject = null;
    ctx.clearRect(0,0,640,480);
    clearAnchor();
    button.textContent = 'Enable camera';
    tracking.textContent = 'MOUSE STUDY';
  }
  function process(hands) {
    ctx.clearRect(0,0,640,480);
    hands.forEach((hand,i) => {
      ctx.strokeStyle = i ? '#edb793' : '#c7e6a2';
      ctx.fillStyle = ctx.strokeStyle;
      ctx.lineWidth = 2;
      for(const [a,b] of connections) {
        ctx.beginPath();ctx.moveTo(hand[a].x*640,hand[a].y*480);ctx.lineTo(hand[b].x*640,hand[b].y*480);ctx.stroke();
      }
      for(const p of hand) {ctx.beginPath();ctx.arc(p.x*640,p.y*480,3,0,Math.PI*2);ctx.fill();}
    });
    const pinches = hands.map((h,i) => ({
      x: 1-(h[4].x+h[8].x)/2, y: (h[4].y+h[8].y)/2,
      pinch: distance(h[4],h[8])/Math.max(distance(h[0],h[9]),0.03) < 0.38,
      // Matching by handedness avoids treating detection order as hand identity.
      id: currentHandedness[i]?.[0]?.categoryName || String(i)
    })).filter(h => h.pinch).sort((a,b) => a.id.localeCompare(b.id));
    tracking.textContent = `HANDS ${hands.length} / 2`;
    if(mouseBusy || !pinches.length) {
      clearAnchor();
      message.textContent = `${hands.length} / 2 hands detected · Pinch thumb and index finger to begin`;
      return;
    }
    const kind = pinches.length === 2 ? 'scale' : mode.value;
    const key = kind + pinches.map(p=>p.id).join();
    let anchor = getAnchor();
    const p = pinches[0];
    if(!anchor || anchor.key !== key) {
      anchor = {key,x:p.x,y:p.y,rotation:fragments.rotation.clone(),position:fragments.position.clone(),scale:fragments.scale.x,distance:pinches.length===2?Math.max(distance(p,pinches[1]),0.05):0};
      setAnchor(anchor);
    }
    if(kind === 'scale') {
      const target = clamp(anchor.scale * distance(p,pinches[1])/anchor.distance,0.3,3);
      fragments.scale.setScalar(fragments.scale.x+(target-fragments.scale.x)*0.22);
    } else if(kind === 'rotate') {
      fragments.rotation.y += (anchor.rotation.y+(p.x-anchor.x)*4-fragments.rotation.y)*0.22;
      fragments.rotation.x += (anchor.rotation.x+(p.y-anchor.y)*3-fragments.rotation.x)*0.22;
    } else {
      fragments.position.x += (anchor.position.x+(p.x-anchor.x)*24-fragments.position.x)*0.22;
      fragments.position.y += (anchor.position.y-(p.y-anchor.y)*16-fragments.position.y)*0.22;
    }
    message.textContent = `${hands.length} / 2 hands detected · ${{scale:'Scaling',rotate:'Rotating',move:'Moving'}[kind]} · Release pinch to stop`;
  }
  let currentHandedness = [];
  function tick(now) {
    if(!active) return;
    try {
      if(video.readyState>=2 && video.currentTime!==lastVideoTime && now-lastDetection>50) {
        lastVideoTime=video.currentTime;lastDetection=now;
        const result=detector.detectForVideo(video,now);
        currentHandedness=result.handedness;
        process(result.landmarks);
      }
      frame=requestAnimationFrame(tick);
    } catch(error) {console.error(error);stop();message.textContent='Tracking interrupted. Please enable the camera again.';}
  }
  button.addEventListener('click', async () => {
    if(active) {stop();message.textContent='Camera off · Mouse controls remain available';return;}
    button.disabled=true;panel.hidden=false;
    message.textContent='Loading the hand tracking model. First use may take a moment…';
    try {
      if(!detector) {
        const {HandLandmarker,FilesetResolver}=await import('https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs');
        const vision=await FilesetResolver.forVisionTasks('https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm');
        const options={baseOptions:{modelAssetPath:'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task',delegate:'GPU'},runningMode:'VIDEO',numHands:2};
        try {detector=await HandLandmarker.createFromOptions(vision,options);}
        catch {options.baseOptions.delegate='CPU';detector=await HandLandmarker.createFromOptions(vision,options);}
      }
      message.textContent='Please allow camera access in your browser…';
      stream=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:640},height:{ideal:480},frameRate:{ideal:24,max:30}},audio:false});
      video.srcObject=stream;
      await video.play();
      active=true;lastVideoTime=-1;lastDetection=0;
      button.textContent='Disable camera';
      frame=requestAnimationFrame(tick);
    } catch(error) {
      console.error(error);stop();
      message.textContent=error.name==='NotAllowedError'?'Camera access denied. Allow camera access in your browser site settings, then retry.':error.name==='NotFoundError'?'No camera found. Check your camera connection.':'Could not start: '+error.message+'. Mouse controls remain available.';
    } finally {button.disabled=false;}
  });
  document.addEventListener('visibilitychange',()=>{clearAnchor();if(document.hidden&&active){stop();message.textContent='Camera paused while this page was hidden. Enable it again to resume.';}});
  window.addEventListener('pagehide',stop);
}
