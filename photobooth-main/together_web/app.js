(() => {
  const pathParts = window.location.pathname.split("/").filter(Boolean);
  const roomId = (pathParts[1] || "").toUpperCase();

  const roomCodeEl = document.getElementById("roomCode");
  const connBadgeEl = document.getElementById("connBadge");
  const transportBadgeEl = document.getElementById("transportBadge");
  const takeBadgeEl = document.getElementById("takeBadge");
  const stageHeadingEl = document.getElementById("stageHeading");
  const stageSubtextEl = document.getElementById("stageSubtext");
  const splitStageEl = document.getElementById("splitStage");
  const hostVideoEl = document.getElementById("hostVideo");
  const hostCanvasEl = document.getElementById("hostCanvas");
  const hostCanvasCtx = hostCanvasEl ? hostCanvasEl.getContext("2d") : null;
  const hostImgEl = document.getElementById("hostImg");
  const hostPlaceholderEl = document.getElementById("hostPlaceholder");
  const guestVideoEl = document.getElementById("guestVideo");
  const guestPlaceholderEl = document.getElementById("guestPlaceholder");
  const camMsgEl = document.getElementById("camMsg");
  const countdownOverlayEl = document.getElementById("countdownOverlay");
  const countdownTakeEl = document.getElementById("countdownTake");
  const countdownNumberEl = document.getElementById("countdownNumber");
  const flashOverlayEl = document.getElementById("flashOverlay");
  const processingOverlayEl = document.getElementById("processingOverlay");
  const processingTextEl = document.getElementById("processingText");
  const errorBannerEl = document.getElementById("errorBanner");
  const poseOverlayEl = document.getElementById("poseOverlay");
  const poseImgEl = document.getElementById("poseImg");
  const poseTitleEl = document.getElementById("poseTitle");
  const poseDescEl = document.getElementById("poseDesc");
  const posePillEl = document.getElementById("posePill");

  const templateNameEl = document.getElementById("templateName");
  const templateMetaEl = document.getElementById("templateMeta");
  const templateImgEl = document.getElementById("templateImg");
  const templateFallbackEl = document.getElementById("templateFallback");
  const progressTextEl = document.getElementById("progressText");
  const takeDotsEl = document.getElementById("takeDots");
  const takeGalleryEl = document.getElementById("takeGallery");
  const takeThumbsEl = document.getElementById("takeThumbs");

  const resultCardEl = document.getElementById("resultCard");
  const resultSubtextEl = document.getElementById("resultSubtext");
  const resultImgEl = document.getElementById("resultImg");
  const resultGifBoxEl = document.getElementById("resultGifBox");
  const resultGifImgEl = document.getElementById("resultGifImg");
  const btnOpenLanding = document.getElementById("btnOpenLanding");
  const landingFeatureHintEl = document.getElementById("landingFeatureHint");
  const supabaseLinkBoxEl = document.getElementById("supabaseLinkBox");
  const sharedLinkInputEl = document.getElementById("sharedLinkInput");
  const btnCopySharedLink = document.getElementById("btnCopySharedLink");
  const uploadErrorBoxEl = document.getElementById("uploadErrorBox");
  const localFallbackActionsEl = document.getElementById("localFallbackActions");
  const btnDownloadPhoto = document.getElementById("btnDownloadPhoto");
  const btnDownloadGif = document.getElementById("btnDownloadGif");

  const btnStartCam = document.getElementById("btnStartCam");
  const btnFlipCam = document.getElementById("btnFlipCam");
  const btnMirror = document.getElementById("btnMirror");

  const previewCanvas = document.getElementById("previewCanvas");
  const captureCanvas = document.getElementById("captureCanvas");

  let ws = null;
  let mediaStream = null;
  let facingMode = "user";
  let mirrored = true;
  let totalTakes = 0;
  let completedTakes = 0;
  let activeTake = 0;
  let frameSize = [1280, 800];
  let splitVertical = false;
  let poseTimer = null;
  let previewTimer = null;
  let reconnectTimer = null;
  let reconnectAttempts = 0;
  let roomClosed = false;
  let hasGifResult = false;
  let localPhotoFallbackUrl = "";
  let localGifFallbackUrl = "";
  let sharedDownloadLinks = { landing: null, photo: null, gif: null, bundle: null };

  if (btnOpenLanding) {
    btnOpenLanding.addEventListener("click", (ev) => {
      if (btnOpenLanding.getAttribute("aria-disabled") === "true") {
        ev.preventDefault();
      }
    });
  }

  function updateSharedDownloadUI(links, uploading = false, errorMsg = "") {
    if (links && typeof links === "object") {
      sharedDownloadLinks = {
        landing: links.landing || sharedDownloadLinks.landing,
        photo: links.photo || sharedDownloadLinks.photo,
        gif: links.gif || sharedDownloadLinks.gif,
        bundle: links.bundle || sharedDownloadLinks.bundle,
      };
    }

    const landingUrl = sharedDownloadLinks.landing;

    if (landingUrl) {
      // Link Landing Page siap: arahkan Guest langsung ke Landing Page seperti mode Solo
      uploadErrorBoxEl.hidden = true;
      if (localFallbackActionsEl) localFallbackActionsEl.hidden = true;
      resultSubtextEl.textContent =
        "✨ Foto selesai! Masuk ke Landing Page untuk unduh Foto, GIF, Raw, & edit stiker.";

      if (btnOpenLanding) {
        btnOpenLanding.hidden = false;
        btnOpenLanding.href = landingUrl;
        btnOpenLanding.removeAttribute("aria-disabled");
        btnOpenLanding.classList.remove("is-disabled");
        btnOpenLanding.textContent = "✨ Masuk ke Landing Page Hasil →";
      }
      if (landingFeatureHintEl) landingFeatureHintEl.hidden = false;

      sharedLinkInputEl.value = landingUrl;
      supabaseLinkBoxEl.hidden = false;
      return;
    }

    if (errorMsg) {
      // Fallback bila upload Supabase / registrasi Landing Page gagal
      uploadErrorBoxEl.textContent = errorMsg;
      uploadErrorBoxEl.hidden = false;
      if (landingFeatureHintEl) landingFeatureHintEl.hidden = true;
      supabaseLinkBoxEl.hidden = true;
      if (btnOpenLanding) {
        btnOpenLanding.hidden = true;
        btnOpenLanding.href = "#";
        btnOpenLanding.setAttribute("aria-disabled", "true");
        btnOpenLanding.classList.add("is-disabled");
      }
      resultSubtextEl.textContent =
        "Landing Page belum dapat dibuka — kamu tetap bisa mengunduh langsung dari room ini.";

      if (localFallbackActionsEl) {
        localFallbackActionsEl.hidden = !localPhotoFallbackUrl;
      }
      if (btnDownloadPhoto && localPhotoFallbackUrl) {
        btnDownloadPhoto.href = `${localPhotoFallbackUrl}&download=1`;
        btnDownloadPhoto.hidden = false;
      }
      if (btnDownloadGif) {
        if (hasGifResult && localGifFallbackUrl) {
          btnDownloadGif.href = `${localGifFallbackUrl}&download=1`;
          btnDownloadGif.hidden = false;
        } else {
          btnDownloadGif.hidden = true;
        }
      }
      return;
    }

    // Masih proses upload ke Supabase & menyiapkan Landing Page
    uploadErrorBoxEl.hidden = true;
    if (localFallbackActionsEl) localFallbackActionsEl.hidden = true;
    if (landingFeatureHintEl) landingFeatureHintEl.hidden = true;
    supabaseLinkBoxEl.hidden = true;
    resultSubtextEl.textContent = uploading
      ? "⏳ Menyiapkan Landing Page hasil foto (sama seperti mode Solo)..."
      : "⏳ Menunggu link Landing Page dari Host...";

    if (btnOpenLanding) {
      btnOpenLanding.hidden = false;
      btnOpenLanding.href = "#";
      btnOpenLanding.setAttribute("aria-disabled", "true");
      btnOpenLanding.classList.add("is-disabled");
      btnOpenLanding.textContent = "⏳ Menyiapkan Landing Page...";
    }
  }

  function showResultCard(payload, scrollIntoView = true) {
    if (!payload) return;
    localPhotoFallbackUrl = payload.photo_preview_url || payload.photo_url || "";
    localGifFallbackUrl = payload.gif_preview_url || payload.gif_url || "";
    hasGifResult = Boolean(localGifFallbackUrl);

    if (localPhotoFallbackUrl) {
      resultImgEl.src = localPhotoFallbackUrl;
      resultCardEl.hidden = false;
      if (scrollIntoView) {
        resultCardEl.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }
    if (hasGifResult) {
      resultGifImgEl.src = localGifFallbackUrl;
      resultGifBoxEl.hidden = false;
    } else {
      resultGifBoxEl.hidden = true;
    }
    updateSharedDownloadUI(
      payload.download_links || {},
      Boolean(payload.uploading),
      payload.error || ""
    );
  }

  if (btnCopySharedLink) {
    btnCopySharedLink.addEventListener("click", () => {
      const val = sharedLinkInputEl.value;
      if (!val) return;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(val).then(() => {
          btnCopySharedLink.textContent = "✓ Tersalin";
          setTimeout(() => {
            btnCopySharedLink.textContent = "Salin";
          }, 1500);
        }).catch(() => {});
      } else {
        sharedLinkInputEl.select();
        document.execCommand("copy");
      }
    });
  }
  let sendingPreview = false;
  let sendingPreviewSince = 0;
  let decodingHost = false;
  let pendingHostBlob = null;
  let pausePreviewUntil = 0;

  // State WebRTC P2P (dengan auto-fallback ke WebSocket biner)
  let webrtcEnabled = false;
  let webrtcConnected = false;
  let webrtcConnecting = false;
  let webrtcTimeoutId = null;
  let iceServers = [{ urls: ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302", "stun:stun.cloudflare.com:3478"] }];
  let peerConnection = null;
  let videoSender = null;

  roomCodeEl.textContent = roomId || "------";
  document.title = roomId ? `Room ${roomId} | Fotoskuy Play Together` : "Fotoskuy Play Together";

  function setStatus(text, tone = "waiting") {
    connBadgeEl.textContent = text;
    connBadgeEl.className = `pill pill-${tone}`;
  }

  function setTransportBadge(mode, detail = "") {
    if (!transportBadgeEl) return;
    transportBadgeEl.hidden = false;
    if (mode === "webrtc") {
      transportBadgeEl.textContent = "WebRTC 30fps";
      transportBadgeEl.className = "pill pill-ready";
    } else if (mode === "connecting") {
      transportBadgeEl.textContent = "Menyambung WebRTC...";
      transportBadgeEl.className = "pill pill-waiting";
    } else {
      transportBadgeEl.textContent = detail ? `WebSocket Aktif (${detail})` : "WebSocket Aktif";
      transportBadgeEl.className = "pill pill-info";
    }
  }

  function waitForIceGathering(pc, maxWaitMs = 1500) {
    if (pc.iceGatheringState === "complete") {
      return Promise.resolve();
    }
    return new Promise((resolve) => {
      let settled = false;
      let srflxTimer = null;

      const done = () => {
        if (settled) return;
        settled = true;
        clearTimeout(hardTimer);
        if (srflxTimer) clearTimeout(srflxTimer);
        pc.removeEventListener("icegatheringstatechange", onState);
        pc.removeEventListener("icecandidate", onCand);
        resolve();
      };

      const onState = () => {
        if (pc.iceGatheringState === "complete") {
          done();
        }
      };

      const onCand = (ev) => {
        if (!ev.candidate) {
          done();
          return;
        }
        // Begitu IP publik STUN (srflx) didapat, beri 150ms lalu kirim offer segera
        if (ev.candidate.candidate && ev.candidate.candidate.includes(" typ srflx ") && !srflxTimer) {
          srflxTimer = setTimeout(done, 150);
        }
      };

      const hardTimer = setTimeout(done, maxWaitMs);
      pc.addEventListener("icegatheringstatechange", onState);
      pc.addEventListener("icecandidate", onCand);
    });
  }

  function closeWebRTC() {
    webrtcConnected = false;
    webrtcConnecting = false;
    if (webrtcTimeoutId) {
      clearTimeout(webrtcTimeoutId);
      webrtcTimeoutId = null;
    }
    videoSender = null;
    if (peerConnection) {
      try {
        peerConnection.ontrack = null;
        peerConnection.onicecandidate = null;
        peerConnection.onconnectionstatechange = null;
        peerConnection.oniceconnectionstatechange = null;
        peerConnection.close();
      } catch (_err) {
        // Abaikan error saat menutup peer
      }
      peerConnection = null;
    }
    if (hostVideoEl) {
      hostVideoEl.srcObject = null;
      hostVideoEl.hidden = true;
    }
  }

  function fallbackToWebSocket(reason) {
    closeWebRTC();
    setTransportBadge("websocket", reason || "Fallback");
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "webrtc_fallback", reason: reason || "timeout" }));
    }
  }

  function scheduleWebRTCTimeout(ms = 14000, reason = "NAT/CGNAT ketat") {
    if (webrtcTimeoutId) {
      clearTimeout(webrtcTimeoutId);
    }
    webrtcTimeoutId = setTimeout(() => {
      if (!webrtcConnected && webrtcConnecting) {
        fallbackToWebSocket(reason);
      }
    }, ms);
  }

  async function startWebRTC() {
    if (!webrtcEnabled || !mediaStream || !ws || ws.readyState !== WebSocket.OPEN) {
      return;
    }
    if (typeof RTCPeerConnection === "undefined") {
      setTransportBadge("websocket");
      return;
    }

    const videoTrack = mediaStream.getVideoTracks()[0];
    if (!videoTrack) return;

    // Jangan batalkan negosiasi WebRTC yang sedang berjalan
    if (webrtcConnecting && peerConnection && peerConnection.connectionState !== "failed" && peerConnection.connectionState !== "closed") {
      return;
    }

    // Jika WebRTC sudah hidup dan user hanya ganti kamera, cukup ganti track tanpa putus koneksi
    if (peerConnection && videoSender && peerConnection.connectionState !== "failed" && peerConnection.connectionState !== "closed") {
      try {
        await videoSender.replaceTrack(videoTrack);
        ws.send(JSON.stringify({ type: "guest_mirror", mirrored }));
        return;
      } catch (_err) {
        // Jika gagal replaceTrack, negosiasi ulang peer baru
      }
    }

    closeWebRTC();
    webrtcConnecting = true;
    setTransportBadge("connecting");

    try {
      const pc = new RTCPeerConnection({ iceServers });
      peerConnection = pc;

      videoSender = pc.addTrack(videoTrack, mediaStream);

      pc.ontrack = (event) => {
        if (peerConnection !== pc || !hostVideoEl) return;
        const stream = (event.streams && event.streams[0]) || new MediaStream([event.track]);
        hostVideoEl.muted = true;
        hostVideoEl.playsInline = true;
        hostVideoEl.setAttribute("webkit-playsinline", "true");
        hostVideoEl.srcObject = stream;
        // Tampilkan elemen video SEBELUM memanggil play() agar tidak ditolak kebijakan visibilitas mobile
        hostVideoEl.hidden = false;
        if (hostCanvasEl) hostCanvasEl.hidden = true;
        hostImgEl.hidden = true;
        hostPlaceholderEl.hidden = true;

        const tryPlayHost = () => {
          hostVideoEl.play().catch(() => {});
        };
        const notifyMediaReady = () => {
          if (peerConnection === pc && ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "webrtc_media_ok" }));
          }
        };
        hostVideoEl.onloadedmetadata = tryPlayHost;
        hostVideoEl.onloadeddata = notifyMediaReady;
        hostVideoEl.onplaying = notifyMediaReady;
        event.track.onunmute = tryPlayHost;
        tryPlayHost();
      };

      pc.onicecandidate = (event) => {
        if (peerConnection !== pc) return;
        if (event.candidate && ws && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({
            type: "webrtc_ice",
            candidate: event.candidate.toJSON(),
          }));
        }
      };

      let disconnectGraceTimer = null;
      const clearDisconnectGrace = () => {
        if (disconnectGraceTimer) {
          clearTimeout(disconnectGraceTimer);
          disconnectGraceTimer = null;
        }
      };

      const markConnected = () => {
        clearDisconnectGrace();
        webrtcConnected = true;
        webrtcConnecting = false;
        if (webrtcTimeoutId) {
          clearTimeout(webrtcTimeoutId);
          webrtcTimeoutId = null;
        }
        setTransportBadge("webrtc");
      };

      pc.onconnectionstatechange = () => {
        if (peerConnection !== pc) return;
        const state = pc.connectionState;
        if (state === "connected") {
          markConnected();
        } else if (state === "disconnected") {
          // Beri jeda 3 detik karena jaringan seluler/Wi-Fi sering pulih otomatis
          clearDisconnectGrace();
          disconnectGraceTimer = setTimeout(() => {
            if (peerConnection === pc && pc.connectionState === "disconnected") {
              fallbackToWebSocket("Koneksi WebRTC terputus");
            }
          }, 3000);
        } else if (state === "failed" || state === "closed") {
          clearDisconnectGrace();
          fallbackToWebSocket("NAT/Firewall");
        }
      };

      pc.oniceconnectionstatechange = () => {
        if (peerConnection !== pc) return;
        const iceState = pc.iceConnectionState;
        if (iceState === "connected" || iceState === "completed") {
          markConnected();
        } else if (iceState === "failed") {
          clearDisconnectGrace();
          fallbackToWebSocket("ICE gagal");
        }
      };

      ws.send(JSON.stringify({ type: "guest_mirror", mirrored }));
      const offer = await pc.createOffer({ offerToReceiveVideo: true, offerToReceiveAudio: false });
      await pc.setLocalDescription(offer);
      await waitForIceGathering(pc, 1500);

      const finalOffer = pc.localDescription || offer;
      if (ws && ws.readyState === WebSocket.OPEN && peerConnection === pc) {
        // Mulai batas tunggu SETELAH offer benar-benar dikirim (16 detik agar cukup untuk jaringan seluler + SSH)
        scheduleWebRTCTimeout(16000, "NAT/CGNAT ketat (Answer)");
        ws.send(JSON.stringify({
          type: "webrtc_offer",
          sdp: finalOffer.sdp,
          sdp_type: finalOffer.type,
        }));
      }
    } catch (_err) {
      fallbackToWebSocket("Error negosiasi");
    }
  }

  function showError(message) {
    if (!message) {
      errorBannerEl.hidden = true;
      errorBannerEl.textContent = "";
      return;
    }
    errorBannerEl.textContent = message;
    errorBannerEl.hidden = false;
  }

  function renderTakeDots() {
    takeDotsEl.replaceChildren();
    if (!totalTakes) return;
    for (let i = 1; i <= totalTakes; i += 1) {
      const dot = document.createElement("span");
      dot.className = "take-dot";
      dot.textContent = String(i);
      if (i <= completedTakes) {
        dot.classList.add("is-done");
      } else if (i === activeTake) {
        dot.classList.add("is-active");
      }
      takeDotsEl.appendChild(dot);
    }
    progressTextEl.textContent = `${completedTakes} / ${totalTakes}`;
    takeBadgeEl.textContent = `Take ${Math.min(completedTakes, totalTakes)} / ${totalTakes}`;
  }

  function applyBackgroundMode(enabled, bgName = "") {
    const isUnified = Boolean(enabled);
    if (splitStageEl) {
      splitStageEl.classList.toggle("is-unified", isUnified);
    }
    if (stageHeadingEl) {
      stageHeadingEl.textContent = isUnified
        ? "Live 1 Tempat Bersama (Virtual Background)"
        : "Live Split Frame (Kamu & Host)";
    }
    if (stageSubtextEl) {
      stageSubtextEl.textContent = isUnified
        ? (bgName ? `Background aktif: ${bgName}` : "Background dihilangkan • Kamu & Host digabung dalam 1 latar")
        : (splitVertical ? "Atas: Host • Bawah: Kamera Kamu" : "Kiri: Host • Kanan: Kamera Kamu");
    }
  }

  function applyRoomInfo(info) {
    totalTakes = Number(info.photo_count) || 1;
    if (Array.isArray(info.frame_size) && info.frame_size.length === 2) {
      frameSize = [Number(info.frame_size[0]) || 1280, Number(info.frame_size[1]) || 800];
    }
    const ratio = Number(info.slot_ratio) || (frameSize[0] / frameSize[1]);
    splitVertical = Boolean(info.split_vertical);
    splitStageEl.style.setProperty("--slot-ratio", String(ratio));
    splitStageEl.classList.toggle("is-vertical", splitVertical);
    if (typeof info.bg_removal_enabled === "boolean") {
      applyBackgroundMode(info.bg_removal_enabled, info.bg_name || "");
    } else if (stageSubtextEl) {
      stageSubtextEl.textContent = splitVertical
        ? "Atas: Host • Bawah: Kamera Kamu"
        : "Kiri: Host • Kanan: Kamera Kamu";
    }

    templateNameEl.textContent = info.template_name || "Template";
    templateMetaEl.textContent = `Total ${totalTakes} kali jepretan • 1 frame split ${splitVertical ? "atas (Host) & bawah (Kamu)" : "kiri (Host) & kanan (Kamu)"}`;
    renderTakeDots();

    const tplUrl = `/api/room/${roomId}/template-preview`;
    templateImgEl.onload = () => {
      templateImgEl.hidden = false;
      templateFallbackEl.hidden = true;
    };
    templateImgEl.onerror = () => {
      templateFallbackEl.textContent = "Preview template tidak tersedia.";
    };
    templateImgEl.src = tplUrl;

    if (info.has_result && info.result) {
      showResultCard(info.result, false);
    }
  }

  function getHalfSize() {
    // Ukuran bidang milik Guest di dalam frame split (kiri-kanan atau atas-bawah)
    return splitVertical
      ? [frameSize[0], frameSize[1] / 2]
      : [frameSize[0] / 2, frameSize[1]];
  }

  function clearPoseUI() {
    if (poseTimer) {
      clearTimeout(poseTimer);
      poseTimer = null;
    }
    if (poseOverlayEl) poseOverlayEl.hidden = true;
    if (posePillEl) posePillEl.hidden = true;
  }

  function showPose(msg) {
    if (!poseOverlayEl) return;
    processingOverlayEl.hidden = true;
    countdownOverlayEl.hidden = true;
    posePillEl.hidden = true;
    poseTitleEl.textContent = msg.title || "";
    poseDescEl.textContent = msg.desc || "";
    poseImgEl.hidden = true;
    if (msg.image_url) {
      poseImgEl.onload = () => { poseImgEl.hidden = false; };
      poseImgEl.onerror = () => { poseImgEl.hidden = true; };
      poseImgEl.src = msg.image_url;
    }
    poseOverlayEl.hidden = false;
    if (poseTimer) clearTimeout(poseTimer);
    poseTimer = setTimeout(() => { poseOverlayEl.hidden = true; poseTimer = null; }, Number(msg.duration_ms) || 2000);
  }

  function drawCroppedToCanvas(canvas, targetW, targetH) {
    const vw = guestVideoEl.videoWidth;
    const vh = guestVideoEl.videoHeight;
    if (!vw || !vh) return false;

    if (canvas.width !== targetW) canvas.width = targetW;
    if (canvas.height !== targetH) canvas.height = targetH;
    const ctx = canvas.getContext("2d");

    const targetRatio = targetW / targetH;
    const srcRatio = vw / vh;
    let sx = 0;
    let sy = 0;
    let sw = vw;
    let sh = vh;

    if (srcRatio > targetRatio) {
      sw = Math.round(vh * targetRatio);
      sx = Math.round((vw - sw) / 2);
    } else {
      sh = Math.round(vw / targetRatio);
      sy = Math.round((vh - sh) / 2);
    }

    ctx.save();
    if (mirrored) {
      ctx.translate(targetW, 0);
      ctx.scale(-1, 1);
    }
    ctx.drawImage(guestVideoEl, sx, sy, sw, sh, 0, 0, targetW, targetH);
    ctx.restore();
    return true;
  }

  function ensureVideosPlaying() {
    if (guestVideoEl && guestVideoEl.srcObject && guestVideoEl.paused) {
      guestVideoEl.play().catch(() => {});
    }
    if (hostVideoEl && hostVideoEl.srcObject && hostVideoEl.paused) {
      hostVideoEl.play().catch(() => {});
    }
  }

  document.addEventListener("pointerdown", ensureVideosPlaying, { passive: true });

  async function startCamera() {
    showError("");
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      const hint = window.isSecureContext
        ? "Browser ini tidak mendukung akses kamera."
        : "Kamera diblokir karena alamat bukan HTTPS. Gunakan link HTTPS dari Host.";
      camMsgEl.textContent = hint;
      showError(hint);
      return;
    }

    if (mediaStream) {
      mediaStream.getTracks().forEach((t) => t.stop());
      mediaStream = null;
    }

    try {
      try {
        mediaStream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: facingMode },
            width: { ideal: 1280 },
            height: { ideal: 720 },
          },
          audio: false,
        });
      } catch (_constraintErr) {
        // Fallback jika kamera HP menolak constraint resolusi 720p
        mediaStream = await navigator.mediaDevices.getUserMedia({
          video: true,
          audio: false,
        });
      }

      guestVideoEl.muted = true;
      guestVideoEl.playsInline = true;
      guestVideoEl.setAttribute("webkit-playsinline", "true");
      guestVideoEl.hidden = false;
      guestVideoEl.srcObject = mediaStream;
      guestPlaceholderEl.hidden = true;
      btnStartCam.textContent = "Kamera Aktif";

      const tryPlayGuest = () => {
        guestVideoEl.play().catch(() => {
          showError("Ketuk layar sekali untuk memutar preview kamera.");
        });
      };
      guestVideoEl.onloadedmetadata = tryPlayGuest;
      tryPlayGuest();

      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "guest_ready", name: "Teman" }));
        if (webrtcEnabled) {
          startWebRTC();
        }
      }
      startPreviewStream();
    } catch (err) {
      guestPlaceholderEl.hidden = false;
      const msg =
        err && err.name === "NotAllowedError"
          ? "Izin kamera ditolak. Izinkan akses kamera di browser lalu klik Aktifkan Kamera."
          : `Tidak bisa membuka kamera (${err?.message || "periksa izin/perangkat"}).`;
      camMsgEl.textContent = msg;
      showError(msg);
    }
  }

  function startPreviewStream() {
    if (previewTimer) clearInterval(previewTimer);
    previewTimer = setInterval(() => {
      // Jeda pengiriman JPEG WebSocket saat WebRTC sedang negosiasi atau sudah aktif
      if (webrtcConnected || webrtcConnecting) return;
      if (!ws || ws.readyState !== WebSocket.OPEN) return;
      if (sendingPreview && Date.now() - sendingPreviewSince < 2000) return;
      if (Date.now() < pausePreviewUntil) return;
      // Backpressure ketat: jangan menumpuk frame di buffer jaringan saat sinyal lambat
      if (ws.bufferedAmount > 48 * 1024) return;
      if (guestVideoEl.readyState < 2) return;

      const [halfW, halfH] = getHalfSize();
      const sendW = 240;
      const sendH = Math.max(80, Math.round(sendW * (halfH / Math.max(1, halfW))));

      if (!drawCroppedToCanvas(previewCanvas, sendW, sendH)) return;
      sendingPreview = true;
      sendingPreviewSince = Date.now();

      // toBlob bekerja asinkron di luar main thread & mengirim binary JPEG (33% lebih hemat dari base64)
      previewCanvas.toBlob(
        (blob) => {
          sendingPreview = false;
          if (!blob || !ws || ws.readyState !== WebSocket.OPEN) return;
          if (webrtcConnected || webrtcConnecting) return;
          if (ws.bufferedAmount > 64 * 1024 || Date.now() < pausePreviewUntil) return;
          ws.send(blob);
        },
        "image/jpeg",
        0.50
      );
    }, 95);
  }

  function renderHostViaImg(jpegBlob, onDone) {
    const url = URL.createObjectURL(jpegBlob);
    hostImgEl.onload = () => {
      URL.revokeObjectURL(url);
      hostImgEl.hidden = false;
      if (hostCanvasEl) hostCanvasEl.hidden = true;
      hostPlaceholderEl.hidden = true;
      onDone();
    };
    hostImgEl.onerror = () => {
      URL.revokeObjectURL(url);
      onDone();
    };
    hostImgEl.src = url;
  }

  function renderHostBlob(blob) {
    if (!blob || webrtcConnected) return;
    if (decodingHost) {
      // Drop frame lama, simpan hanya frame terbaru agar tidak ada delay menumpuk
      pendingHostBlob = blob;
      return;
    }
    decodingHost = true;

    const finishDecode = () => {
      decodingHost = false;
      if (pendingHostBlob) {
        const nextBlob = pendingHostBlob;
        pendingHostBlob = null;
        renderHostBlob(nextBlob);
      }
    };

    // WebSocket binary Blob memiliki type kosong ("") — pastikan bertipe image/jpeg agar semua browser mau decode
    const jpegBlob = blob.type ? blob : new Blob([blob], { type: "image/jpeg" });

    if (hostCanvasEl && hostCanvasCtx && typeof createImageBitmap === "function") {
      createImageBitmap(jpegBlob)
        .then((bitmap) => {
          if (hostCanvasEl.width !== bitmap.width || hostCanvasEl.height !== bitmap.height) {
            hostCanvasEl.width = bitmap.width;
            hostCanvasEl.height = bitmap.height;
          }
          hostCanvasCtx.drawImage(bitmap, 0, 0);
          bitmap.close();
          hostCanvasEl.hidden = false;
          hostImgEl.hidden = true;
          hostPlaceholderEl.hidden = true;
          finishDecode();
        })
        .catch(() => {
          renderHostViaImg(jpegBlob, finishDecode);
        });
    } else {
      renderHostViaImg(jpegBlob, finishDecode);
    }
  }

  function triggerFlash() {
    flashOverlayEl.classList.add("is-flashing");
    requestAnimationFrame(() => {
      setTimeout(() => {
        flashOverlayEl.classList.remove("is-flashing");
      }, 90);
    });
  }

  function captureAndSendHD(takeNum) {
    // Berhentikan sementara preview fallback agar foto tidak antre
    pausePreviewUntil = Date.now() + 1500;
    triggerFlash();
    countdownOverlayEl.hidden = true;
        clearPoseUI();

    // Jangan ambil snapshot terlalu besar pada perangkat guest.
    // 640 px cukup untuk setengah frame template dan jauh lebih ringan.
    const [halfW, halfH] = getHalfSize();
    const sourceHalfW = Math.max(1, Math.round(halfW));
    const sourceHalfH = Math.max(1, Math.round(halfH));
    const captureW = Math.min(640, sourceHalfW);
    const captureH = Math.max(
      120,
      Math.round(captureW * (sourceHalfH / sourceHalfW))
    );

    if (!drawCroppedToCanvas(captureCanvas, captureW, captureH)) {
      showError("Frame kamera belum siap. Silakan coba kembali.");
      return;
    }

    // toBlob asinkron sehingga video dan UI tidak membeku, lalu kirim sebagai guest_capture agar take sinkron
    captureCanvas.toBlob(
      (blob) => {
        if (!blob) {
          showError("Foto tidak berhasil diproses.");
          return;
        }
        const reader = new FileReader();
        reader.onloadend = () => {
          if (!ws || ws.readyState !== WebSocket.OPEN) {
            showError("Koneksi ke Host terputus saat mengirim foto.");
            return;
          }
          const resultStr = typeof reader.result === "string" ? reader.result : "";
          const b64 = resultStr.includes(",") ? resultStr.split(",", 2)[1] : "";
          if (b64) {
            ws.send(JSON.stringify({ type: "guest_capture", take: takeNum, jpeg_b64: b64 }));
          }
        };
        reader.readAsDataURL(blob);
      },
      "image/jpeg",
      0.86
    );
  }

  function handleMessage(msg) {
    switch (msg.type) {
      case "welcome":
        applyRoomInfo(msg);
        webrtcEnabled = Boolean(msg.webrtc_enabled);
        if (Array.isArray(msg.ice_servers) && msg.ice_servers.length > 0) {
          iceServers = msg.ice_servers;
        }
        setStatus("Terhubung ke Host", "ready");
        showError("");
        if (webrtcEnabled && mediaStream) {
          startWebRTC();
        } else if (!webrtcEnabled) {
          setTransportBadge("websocket", "Host tanpa aiortc");
        }
        break;

      case "webrtc_answer":
        if (peerConnection && msg.sdp) {
          // Perpanjang batas tunggu 12 detik untuk menyelesaikan ICE + DTLS setelah Answer diterima
          scheduleWebRTCTimeout(12000, "NAT/CGNAT ketat (ICE)");
          peerConnection
            .setRemoteDescription({ type: msg.sdp_type || "answer", sdp: msg.sdp })
            .catch(() => {
              fallbackToWebSocket("Answer error");
            });
        }
        break;

      case "webrtc_unavailable":
        closeWebRTC();
        setTransportBadge("websocket");
        break;

      case "host_frame":
        if (msg.jpeg_b64) {
          hostImgEl.src = `data:image/jpeg;base64,${msg.jpeg_b64}`;
          hostImgEl.hidden = false;
          hostPlaceholderEl.hidden = true;
        }
        break;

      case "pose":
        showPose(msg);
        break;

      case "countdown":
        processingOverlayEl.hidden = true;
        if (poseOverlayEl) poseOverlayEl.hidden = true;
        if (posePillEl) {
          posePillEl.textContent = msg.pose_title ? `POSE: ${msg.pose_title}` : "";
          posePillEl.hidden = !msg.pose_title;
        }
        activeTake = Number(msg.take) || 1;
        totalTakes = Number(msg.total) || totalTakes;
        countdownTakeEl.textContent = `TAKE ${activeTake} / ${totalTakes}`;
        countdownNumberEl.textContent = String(msg.seconds_left);
        countdownOverlayEl.hidden = false;
        renderTakeDots();
        break;

      case "capture_now":
        captureAndSendHD(Number(msg.take) || activeTake || 1);
        break;

      case "take_saved":
        completedTakes = Math.max(completedTakes, Number(msg.take) || 0);
        activeTake = 0;
        renderTakeDots();
        if (msg.preview_b64) {
          takeGalleryEl.hidden = false;
          const img = document.createElement("img");
          img.src = `data:image/jpeg;base64,${msg.preview_b64}`;
          img.alt = `Hasil take ${msg.take} dari ${msg.total}`;
          takeThumbsEl.appendChild(img);
        }
        break;

      case "processing":
        countdownOverlayEl.hidden = true;
        clearPoseUI();
        processingTextEl.textContent = msg.message || "Host sedang memproses hasil foto...";
        processingOverlayEl.hidden = false;
        setStatus("Memproses hasil...", "waiting");
        break;

      case "result":
        countdownOverlayEl.hidden = true;
        clearPoseUI();
        processingOverlayEl.hidden = true;
        setStatus("Foto selesai!", "ready");
        sharedDownloadLinks = { landing: null, photo: null, gif: null, bundle: null };
        showResultCard(msg, true);
        break;

      case "download_links": {
        const hadLanding = Boolean(sharedDownloadLinks.landing);
        updateSharedDownloadUI(msg.links || {}, Boolean(msg.uploading), msg.error || "");
        if (!hadLanding && sharedDownloadLinks.landing && !resultCardEl.hidden) {
          resultCardEl.scrollIntoView({ behavior: "smooth", block: "start" });
        }
        break;
      }

      case "bg_mode":
        applyBackgroundMode(Boolean(msg.enabled), msg.bg_name || "");
        break;

      case "reset":
        completedTakes = 0;
        activeTake = 0;
        hasGifResult = false;
        sharedDownloadLinks = { landing: null, photo: null, gif: null, bundle: null };
        countdownOverlayEl.hidden = true;
        clearPoseUI();
        processingOverlayEl.hidden = true;
        resultCardEl.hidden = true;
        resultGifBoxEl.hidden = true;
        if (landingFeatureHintEl) landingFeatureHintEl.hidden = true;
        if (localFallbackActionsEl) localFallbackActionsEl.hidden = true;
        supabaseLinkBoxEl.hidden = true;
        uploadErrorBoxEl.hidden = true;
        takeGalleryEl.hidden = true;
        takeThumbsEl.replaceChildren();
        renderTakeDots();
        setStatus("Siap foto ulang", "ready");
        break;

      case "room_full":
        roomClosed = true;
        setStatus("Room penuh", "error");
        showError(msg.message || "Room ini sudah penuh (2/2 peserta).");
        break;

      case "room_closed":
        handleRoomClosed(msg.reason || "Room telah ditutup oleh Host.");
        break;

      case "error":
        showError(msg.message || "Terjadi kesalahan koneksi.");
        break;

      default:
        break;
    }
  }

  function handleRoomClosed(reason) {
    roomClosed = true;
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (previewTimer) {
      clearInterval(previewTimer);
      previewTimer = null;
    }
    closeWebRTC();
    if (mediaStream) {
      mediaStream.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch (_err) {}
      });
      mediaStream = null;
      if (guestVideoEl) {
        guestVideoEl.srcObject = null;
      }
    }
    if (ws && ws.readyState !== WebSocket.CLOSED) {
      try {
        ws.close(1000, "Room closed");
      } catch (_err) {}
    }
    countdownOverlayEl.hidden = true;
    clearPoseUI();
    processingOverlayEl.hidden = true;
    if (sharedDownloadLinks.landing) {
      setStatus("Sesi selesai", "ready");
      showError("Room telah ditutup oleh Host. Kamu tetap bisa masuk ke Landing Page hasil foto di samping/bawah.");
    } else {
      setStatus("Room ditutup", "error");
      showError(reason || "Room telah ditutup oleh Host.");
    }
  }

  function connectWebSocket() {
    if (!roomId || roomClosed) return;
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }

    const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${wsProto}//${window.location.host}/ws/${roomId}`;
    setStatus("Menghubungkan...", "waiting");

    ws = new WebSocket(wsUrl);
    ws.binaryType = "blob";
    ws.onopen = () => {
      reconnectAttempts = 0;
      setStatus("Terhubung ke Host", "ready");
      if (mediaStream) {
        ws.send(JSON.stringify({ type: "guest_ready", name: "Teman" }));
      }
    };

    ws.onmessage = (event) => {
      if (event.data instanceof Blob) {
        renderHostBlob(event.data);
        return;
      }
      try {
        const parsed = JSON.parse(event.data);
        handleMessage(parsed);
      } catch (_err) {
        // Abaikan pesan yang tidak valid
      }
    };

    ws.onclose = () => {
      closeWebRTC();
      if (roomClosed) return;
      reconnectAttempts += 1;
      setStatus("Terputus — memeriksa room...", "waiting");
      // Cek apakah room memang sudah ditutup oleh Host agar tidak loop reconnect selamanya
      fetch(`/api/room/${roomId}/info`, { cache: "no-store" })
        .then((res) => {
          if (res.status === 404 || res.status === 410) {
            handleRoomClosed("Room telah ditutup oleh Host.");
            return;
          }
          if (!res.ok && reconnectAttempts >= 2) {
            handleRoomClosed("Room sudah ditutup oleh Host.");
            return;
          }
          setStatus("Terputus — menyambung ulang...", "waiting");
          reconnectTimer = setTimeout(connectWebSocket, 2500);
        })
        .catch(() => {
          if (reconnectAttempts >= 2) {
            handleRoomClosed("Room telah ditutup oleh Host.");
            return;
          }
          setStatus("Terputus — menyambung ulang...", "waiting");
          reconnectTimer = setTimeout(connectWebSocket, 2500);
        });
    };

    ws.onerror = () => {
      // Penanganan reconnect dilakukan oleh onclose
    };
  }

  window.addEventListener("pagehide", () => {
    closeWebRTC();
    if (ws && ws.readyState === WebSocket.OPEN) {
      try {
        ws.close(1000, "Guest menutup halaman");
      } catch (_err) {}
    }
  });

  btnStartCam.addEventListener("click", () => {
    startCamera();
  });

  btnFlipCam.addEventListener("click", () => {
    facingMode = facingMode === "user" ? "environment" : "user";
    mirrored = facingMode === "user";
    guestVideoEl.classList.toggle("is-mirrored", mirrored);
    btnMirror.setAttribute("aria-pressed", String(mirrored));
    btnMirror.textContent = mirrored ? "Mirror: Aktif" : "Mirror: Mati";
    startCamera();
  });

  btnMirror.addEventListener("click", () => {
    mirrored = !mirrored;
    guestVideoEl.classList.toggle("is-mirrored", mirrored);
    btnMirror.setAttribute("aria-pressed", String(mirrored));
    btnMirror.textContent = mirrored ? "Mirror: Aktif" : "Mirror: Mati";
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "guest_mirror", mirrored }));
    }
  });

  // Muat info awal room via HTTP, hubungkan WebSocket, dan coba aktifkan kamera otomatis
  fetch(`/api/room/${roomId}/info`)
    .then((res) => (res.ok ? res.json() : Promise.reject(new Error("Room tidak ditemukan"))))
    .then((info) => {
      applyRoomInfo(info);
      connectWebSocket();
      startCamera();
    })
    .catch((err) => {
      roomClosed = true;
      setStatus("Room tidak tersedia", "error");
      showError(err.message || "Room tidak ditemukan atau sudah ditutup.");
    });
})();
