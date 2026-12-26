// Static product captures from the actual app with sample records.
const PREVIEWS = {
  profile: {
    name: "app-profile", width: 980, height: 633,
    alt: "Threadly’s approved App Profile with sample product facts and core features.",
    mobile: { name: "app-profile-mobile", width: 522, height: 594 },
  },
  templates: {
    name: "templates", width: 980, height: 325,
    alt: "Tailored template cards with sample fit scores and notes about the opening and development.",
    mobile: { name: "templates-mobile", width: 480, height: 325 },
  },
  script: {
    name: "script", width: 980, height: 663,
    alt: "An editable hook and script in Create Video.",
    mobile: { name: "script-mobile", width: 480, height: 590 },
  },
  render: {
    name: "hook-story", width: 1960, height: 1254,
    alt: "A completed Hook + Story render with model, resolution and backdrop settings beside the portrait video preview.",
    mobile: { name: "hook-story-mobile", width: 960, height: 2238 },
  },
  demo: {
    name: "demo-cta", width: 1960, height: 1450,
    alt: "Demo + CTA framing, opening text and end card controls, with a phone preview and clip trimming.",
    mobile: { name: "demo-cta-mobile", width: 960, height: 2568 },
  },
  outcomes: {
    name: "analytics", width: 980, height: 733,
    alt: "Analytics compares two sample posts by recorded views and verdict.",
    mobile: { name: "analytics-mobile", width: 459, height: 471 },
  },
};

function previewPath(name) {
  return "/feature-previews/" + name + ".webp";
}

export default function FeaturePreview({ id }) {
  const { name, width, height, alt, mobile } = PREVIEWS[id];

  return (
    <figure className="features-figure" data-testid={"features-preview-" + id}>
      <div className="features-media">
        <picture className="border-gradient">
          <source
            media="(max-width: 700px)"
            srcSet={previewPath(mobile.name)}
            width={mobile.width}
            height={mobile.height}
          />
          <img
            src={previewPath(name)}
            width={width}
            height={height}
            alt={alt}
            loading={id === "profile" ? "eager" : "lazy"}
            decoding="async"
          />
        </picture>
      </div>
    </figure>
  );
}
