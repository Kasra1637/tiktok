import { useEffect, useRef, useState } from "react";
import { Mic, Square, Trash2, Upload } from "lucide-react";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import { GroupLabel } from "../SectionCard";
import { api, getErrorMessage } from "../../lib/api";

/**
 * Your voice (Kasra's order, Dec 21 2026): the character's own
 * cloned voice, seated in the character setup beside the
 * character's photo, because the voice is a property of the
 * character exactly the way the photo is — given once, then
 * standing behind every video until it is replaced or removed.
 *
 * The shape of the seat follows the consent design. The sample —
 * recorded here through the microphone, or uploaded as an
 * existing voice note — must BEGIN with the founder reading the
 * agreement line aloud (the server serves the line, so the words
 * read and the words checked are one string), the founder ticks
 * that they read it, and types what they said, starting with that
 * line. The server makes the clone from the sample and speaks one
 * line back in it; only Keep writes the voice onto the character.
 * Record again throws the staged clone and its sample away whole.
 * Delete removes the saved voice whole — clone and sample
 * together — in one action.
 *
 * When the server has no voice-service key the feature is off,
 * and the seat says so in its own face: no sample is offered, and
 * no clone is pretended into existence.
 */
export default function CharacterVoiceControl({ profileId, busy = false }) {
  const [state, setState] = useState(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [replacing, setReplacing] = useState(false);
  const [staged, setStaged] = useState(null);
  const [sampleFile, setSampleFile] = useState(null);
  const [transcript, setTranscript] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [recording, setRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const fileRef = useRef(null);
  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);

  useEffect(() => {
    let live = true;
    setLoading(true);
    setStaged(null);
    setReplacing(false);
    setSampleFile(null);
    setTranscript("");
    setAgreed(false);
    setError("");
    api
      .getProfileVoice(profileId)
      .then((data) => {
        if (live) setState(data);
      })
      .catch((err) => {
        if (live) setError(getErrorMessage(err));
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [profileId]);

  useEffect(
    () => () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        try {
          recorderRef.current.stop();
        } catch {
          /* the recorder is already gone */
        }
      }
    },
    []
  );

  const startRecording = async () => {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        if (timerRef.current) window.clearInterval(timerRef.current);
        setRecording(false);
        const type = recorder.mimeType || "audio/webm";
        const blob = new Blob(chunksRef.current, { type });
        const ext = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
        setSampleFile(new File([blob], `voice-sample.${ext}`, { type }));
      };
      recorderRef.current = recorder;
      recorder.start();
      setRecordSeconds(0);
      setRecording(true);
      timerRef.current = window.setInterval(
        () => setRecordSeconds((seconds) => seconds + 1),
        1000
      );
    } catch {
      setError("Recording is not available here. Upload a recording instead.");
    }
  };

  const stopRecording = () => {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
  };

  const makeClone = async () => {
    if (!sampleFile) return;
    setWorking(true);
    setError("");
    try {
      const form = new FormData();
      form.append("file", sampleFile);
      form.append("agreed", agreed ? "true" : "false");
      form.append("transcript", transcript);
      const data = await api.sampleProfileVoice(profileId, form);
      setStaged({
        voice_id: data.voice_id,
        asset_id: data.asset_id,
        previewUrl: `data:${data.preview_media_type || "audio/mpeg"};base64,${data.preview_audio}`,
      });
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setWorking(false);
    }
  };

  const keepVoice = async () => {
    if (!staged) return;
    setWorking(true);
    setError("");
    try {
      const data = await api.acceptProfileVoice(profileId, {
        voice_id: staged.voice_id,
        asset_id: staged.asset_id,
      });
      setState(data);
      setStaged(null);
      setReplacing(false);
      setSampleFile(null);
      setTranscript("");
      setAgreed(false);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setWorking(false);
    }
  };

  const discardVoice = async () => {
    if (!staged) return;
    setWorking(true);
    setError("");
    try {
      await api.discardProfileVoice(profileId, {
        voice_id: staged.voice_id,
        asset_id: staged.asset_id,
      });
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setWorking(false);
      setStaged(null);
      setSampleFile(null);
    }
  };

  const deleteVoice = async () => {
    setWorking(true);
    setError("");
    try {
      const data = await api.deleteProfileVoice(profileId);
      setState(data);
      setReplacing(false);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setWorking(false);
    }
  };

  const disabled = busy || working;
  const voice = state?.voice || null;
  const showSetup = Boolean(state?.enabled) && !staged && (!voice || replacing);

  return (
    <div className="space-y-3" data-testid="profile-voice">
      <GroupLabel icon={Mic} className="pick-head">Your voice</GroupLabel>
      {loading ? (
        <p className="text-sm text-muted-foreground">Loading your voice…</p>
      ) : !state?.enabled ? (
        <p className="text-sm text-muted-foreground" data-testid="profile-voice-off">
          Voice cloning is not switched on yet.
        </p>
      ) : (
        <>
          {voice && !replacing && !staged && (
            <div className="space-y-2">
              <p className="text-sm" data-testid="profile-voice-saved">
                Your voice is saved
                {voice.sampled_at
                  ? ` — recorded ${new Date(voice.sampled_at).toLocaleDateString()}.`
                  : "."}{" "}
                Pick “My voice” beside Character talks, and your videos speak in it.
              </p>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={disabled}
                  onClick={() => setReplacing(true)}
                  data-testid="profile-voice-replace"
                >
                  Record a new voice
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={disabled}
                  busy={working}
                  onClick={deleteVoice}
                  data-testid="profile-voice-delete"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Delete voice
                </Button>
              </div>
            </div>
          )}

          {staged && (
            <div className="space-y-2">
              <p className="text-sm">This is your voice, speaking:</p>
              <audio
                controls
                src={staged.previewUrl}
                data-testid="profile-voice-preview"
                className="w-full"
              />
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="accent"
                  size="sm"
                  disabled={disabled}
                  busy={working}
                  onClick={keepVoice}
                  data-testid="profile-voice-accept"
                >
                  Keep this voice
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={disabled}
                  busy={working}
                  onClick={discardVoice}
                  data-testid="profile-voice-discard"
                >
                  Record again
                </Button>
              </div>
            </div>
          )}

          {showSetup && (
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">
                Record or upload about 30 seconds of your own voice, speaking
                clearly. Start by reading this line aloud:
              </p>
              <p
                className="rounded-lg border border-[color:var(--hairline)] bg-secondary/30 px-3 py-2 text-sm"
                data-testid="profile-voice-agreement"
              >
                {state.agreement_line}
              </p>
              <p className="text-sm text-muted-foreground">
                Then keep talking in your normal voice until about 30 seconds
                have passed.
              </p>
              <div className="flex flex-wrap gap-2">
                {recording ? (
                  <Button
                    variant="accent"
                    size="sm"
                    onClick={stopRecording}
                    data-testid="profile-voice-record-stop"
                  >
                    <Square className="h-3.5 w-3.5" /> Stop — {recordSeconds}s
                  </Button>
                ) : (
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={disabled}
                    onClick={startRecording}
                    data-testid="profile-voice-record"
                  >
                    <Mic className="h-3.5 w-3.5" /> Record
                  </Button>
                )}
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={disabled || recording}
                  onClick={() => fileRef.current?.click()}
                  data-testid="profile-voice-upload"
                >
                  <Upload className="h-3.5 w-3.5" /> Upload a recording
                </Button>
                <input
                  ref={fileRef}
                  type="file"
                  className="hidden"
                  accept="audio/*,.mp3,.m4a,.wav,.webm,.ogg"
                  aria-label="Voice sample file"
                  onChange={(event) => {
                    setSampleFile(event.target.files?.[0] || null);
                    event.target.value = "";
                  }}
                />
              </div>
              {sampleFile && (
                <p className="text-sm" data-testid="profile-voice-sample-ready">
                  Sample ready: {sampleFile.name}
                </p>
              )}
              <div className="space-y-1">
                <label className="text-sm font-semibold" htmlFor="profile-voice-transcript">
                  What you said, starting with the agreement line
                </label>
                <textarea
                  id="profile-voice-transcript"
                  data-testid="profile-voice-transcript"
                  className="w-full rounded-lg border border-[color:var(--hairline)] bg-transparent px-3 py-2 text-sm"
                  rows={3}
                  value={transcript}
                  disabled={disabled}
                  onChange={(event) => setTranscript(event.target.value)}
                />
              </div>
              <label className="flex items-start gap-2 text-sm">
                <Checkbox
                  checked={agreed}
                  disabled={disabled}
                  onCheckedChange={(value) => setAgreed(Boolean(value))}
                  data-testid="profile-voice-agreed"
                />
                <span>
                  This is my own voice, and I read the agreement line aloud at
                  the start of the sample.
                </span>
              </label>
              <Button
                variant="accent"
                size="sm"
                disabled={disabled || recording || !sampleFile || !agreed || !transcript.trim()}
                busy={working}
                onClick={makeClone}
                data-testid="profile-voice-sample"
              >
                Make my clone
              </Button>
            </div>
          )}
        </>
      )}
      {error && (
        <p className="text-sm text-destructive-text" role="alert" data-testid="profile-voice-error">
          {error}
        </p>
      )}
    </div>
  );
}
