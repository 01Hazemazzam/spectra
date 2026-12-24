import * as algorithms from "../../../../../documentation/algorithms/ALGORITHMS.md";
import * as conventions from "../../../../../documentation/theory/CONVENTIONS.md";
import * as theory from "../../../../../documentation/theory/THEORY.md";
import * as guide from "../../../../../documentation/USER_GUIDE.md";
import * as validation from "../../../../../documentation/validation/VALIDATION.md";

export const DOCUMENTS = [
  { id: "guide", name: "User guide", ...guide },
  { id: "theory", name: "Theory", ...theory },
  { id: "algorithms", name: "Algorithms", ...algorithms },
  { id: "conventions", name: "Conventions", ...conventions },
  { id: "validation", name: "Validation", ...validation },
];
