/**
 * Webcam Capture Logic - Fluxo Separado e Tátil (Central de Créditos)
 */
document.addEventListener("DOMContentLoaded", () => {
    const modal = document.getElementById("camera-modal");
    const btnOpenModal = document.getElementById("btn-open-camera-modal");
    const btnCloseModal = document.getElementById("btn-close-camera");

    const video = document.getElementById("webcam-video");
    const canvas = document.getElementById("webcam-canvas");
    const snapshotImg = document.getElementById("modal-photo-snapshot");

    const btnCaptureNow = document.getElementById("btn-capture-now");
    const confirmActions = document.getElementById("modal-confirm-actions");
    const btnRetake = document.getElementById("btn-retake");
    const btnUsePhoto = document.getElementById("btn-use-photo");

    const formPhotoPreview = document.getElementById("form-photo-preview");
    const formPhotoPlaceholder = document.getElementById("form-photo-placeholder");
    const inputFotoBase64 = document.getElementById("id_foto_base64");
    const inputFotoArquivo = document.getElementById("id_foto");

    let stream = null;
    let capturedDataUrl = "";
    let abrindoCamera = false;
    let modalAberto = false;

    function pararStreamCamera() {
        if (stream) {
            stream.getTracks().forEach((track) => track.stop());
            stream = null;
        }
        if (video) {
            video.pause();
            video.srcObject = null;
        }
    }

    function fecharCamera() {
        modalAberto = false;
        pararStreamCamera();
        if (modal) modal.classList.add("hidden");
    }

    async function abrirCamera() {
        if (!modal || !video || abrindoCamera) return;
        if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
            if (window.BandexUI) window.BandexUI.toast("Câmera indisponível neste navegador ou contexto (é necessário acesso via HTTPS ou localhost).", "error");
            return;
        }
        abrindoCamera = true;
        modalAberto = true;
        capturedDataUrl = "";
        modal.classList.remove("hidden");

        if (snapshotImg) snapshotImg.classList.add("hidden");
        video.classList.remove("hidden");
        if (btnCaptureNow) btnCaptureNow.classList.remove("hidden");
        if (confirmActions) confirmActions.classList.add("hidden");

        try {
            const novoStream = await navigator.mediaDevices.getUserMedia({
                video: {
                    width: { ideal: 640 },
                    height: { ideal: 640 },
                    facingMode: "user",
                },
                audio: false,
            });
            // Se o usuário fechou o modal enquanto aguardava a permissão, libera o hardware imediatamente
            if (!modalAberto) {
                novoStream.getTracks().forEach((track) => track.stop());
                return;
            }
            stream = novoStream;
            video.srcObject = stream;
            await video.play();
        } catch (err) {
            let detalhe = "Não foi possível acessar a câmera.";
            if (err && err.name === "NotAllowedError") {
                detalhe = "Permissão de acesso à câmera negada pelo navegador.";
            } else if (err && err.name === "NotFoundError") {
                detalhe = "Nenhuma câmera conectada foi encontrada.";
            }
            if (window.BandexUI) window.BandexUI.toast(detalhe, "error");
            fecharCamera();
        } finally {
            abrindoCamera = false;
        }
    }

    if (btnOpenModal) {
        btnOpenModal.addEventListener("click", abrirCamera);
    }

    if (btnCloseModal) {
        btnCloseModal.addEventListener("click", fecharCamera);
    }

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && modal && !modal.classList.contains("hidden")) {
            fecharCamera();
        }
    });

    window.addEventListener("pagehide", fecharCamera);
    window.addEventListener("beforeunload", fecharCamera);

    if (btnCaptureNow) {
        btnCaptureNow.addEventListener("click", () => {
            if (!video || !canvas) return;

            const ctx = canvas.getContext("2d");
            canvas.width = 400;
            canvas.height = 400;

            const minDim = Math.min(video.videoWidth || 400, video.videoHeight || 400);
            const startX = ((video.videoWidth || 400) - minDim) / 2;
            const startY = ((video.videoHeight || 400) - minDim) / 2;

            ctx.drawImage(video, startX, startY, minDim, minDim, 0, 0, 400, 400);

            capturedDataUrl = canvas.toDataURL("image/jpeg", 0.90);

            pararStreamCamera();
            if (snapshotImg) {
                snapshotImg.src = capturedDataUrl;
                snapshotImg.classList.remove("hidden");
            }
            video.classList.add("hidden");
            btnCaptureNow.classList.add("hidden");
            confirmActions.classList.remove("hidden");
        });
    }

    if (btnRetake) {
        btnRetake.addEventListener("click", () => {
            abrirCamera();
        });
    }

    if (btnUsePhoto) {
        btnUsePhoto.addEventListener("click", () => {
            if (capturedDataUrl) {
                if (inputFotoArquivo) inputFotoArquivo.value = "";
                if (inputFotoBase64) inputFotoBase64.value = capturedDataUrl;
                if (formPhotoPreview) {
                    formPhotoPreview.src = capturedDataUrl;
                    formPhotoPreview.classList.remove("hidden");
                }
                if (formPhotoPlaceholder) {
                    formPhotoPlaceholder.classList.add("hidden");
                }
            }
            fecharCamera();
        });
    }
});
