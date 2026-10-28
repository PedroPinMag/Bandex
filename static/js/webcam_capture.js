/**
 * Webcam Capture Logic (Central de Créditos)
 */
document.addEventListener("DOMContentLoaded", () => {
    const video = document.getElementById("webcam-video");
    const canvas = document.getElementById("webcam-canvas");
    const photoPreview = document.getElementById("photo-preview");
    const inputFotoBase64 = document.getElementById("id_foto_base64");
    const btnStart = document.getElementById("btn-start-webcam");
    const btnCapture = document.getElementById("btn-capture-photo");
    const btnRetake = document.getElementById("btn-retake-photo");
    const webcamWrapper = document.getElementById("webcam-wrapper");

    let stream = null;

    if (!btnStart || !video || !canvas) return;

    btnStart.addEventListener("click", async () => {
        try {
            stream = await navigator.mediaDevices.getUserMedia({
                video: {
                    width: { ideal: 640 },
                    height: { ideal: 640 },
                    facingMode: "user",
                },
                audio: false,
            });
            video.srcObject = stream;
            video.play();
            webcamWrapper.classList.remove("hidden");
            btnStart.classList.add("hidden");
            btnCapture.classList.remove("hidden");
        } catch (err) {
            alert("Não foi possível acessar a webcam: " + err.message);
        }
    });

    btnCapture.addEventListener("click", () => {
        if (!stream) return;

        const ctx = canvas.getContext("2d");
        canvas.width = 400;
        canvas.height = 400;

        // Desenha frame centralizado e recortado quadrado
        const minDim = Math.min(video.videoWidth, video.videoHeight);
        const startX = (video.videoWidth - minDim) / 2;
        const startY = (video.videoHeight - minDim) / 2;

        ctx.drawImage(video, startX, startY, minDim, minDim, 0, 0, 400, 400);

        const dataUrl = canvas.toDataURL("image/jpeg", 0.88);
        inputFotoBase64.value = dataUrl;

        if (photoPreview) {
            photoPreview.src = dataUrl;
            photoPreview.classList.remove("hidden");
        }

        // Para a câmera
        stream.getTracks().forEach((track) => track.stop());
        video.pause();
        video.srcObject = null;

        webcamWrapper.classList.add("hidden");
        btnCapture.classList.add("hidden");
        btnRetake.classList.remove("hidden");
    });

    if (btnRetake) {
        btnRetake.addEventListener("click", () => {
            btnRetake.classList.add("hidden");
            btnStart.classList.remove("hidden");
            inputFotoBase64.value = "";
        });
    }
});
