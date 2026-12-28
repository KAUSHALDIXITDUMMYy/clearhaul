import { clock } from "../lib/format";
import { LEVELS } from "../lib/risk";
import type { Checkpoint } from "../types";

/** Popup body, built with textContent so no API text is ever parsed as HTML. */
export function checkpointCard(checkpoint: Checkpoint): HTMLElement {
  const add = (parent: HTMLElement, tag: string, text: string, className = "") => {
    const element = document.createElement(tag);
    element.textContent = text;
    element.className = className;
    parent.append(element);
    return element;
  };
  const card = document.createElement("div");
  card.className = "map-card";
  const head = add(card, "div", "", "map-card-head");
  add(head, "strong", `Mile ${Math.round(checkpoint.mile)}`);
  const { name, color, ink } = LEVELS[checkpoint.level];
  const badge = add(head, "span", name, "badge");
  badge.style.background = color;
  badge.style.color = ink;
  add(card, "div", clock(checkpoint.eta, checkpoint.timezone));
  const list = add(card, "dl", "");
  const rows = [
    ["Wind", `${checkpoint.wind_mph.toFixed(1)} mph (gusts ${Math.round(checkpoint.gust_mph)})`],
    ["Rain", `${checkpoint.rain_in_hr.toFixed(2)} in/hr`],
    ["Snow", `${checkpoint.snow_in_hr.toFixed(1)} in/hr`],
  ];
  for (const [term, value] of rows) {
    add(list, "dt", term);
    add(list, "dd", value);
  }
  return card;
}
