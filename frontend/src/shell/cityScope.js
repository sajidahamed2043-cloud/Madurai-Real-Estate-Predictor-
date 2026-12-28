import { createElement } from "react";

// A different key unmounts the previous city's state, requests and result panels.
export function createCityScope(Content, cityId, props) {
  return createElement(Content, { ...props, key: cityId });
}
