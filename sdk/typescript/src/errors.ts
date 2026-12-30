/** The base of every error that this package raises about a machine. */
export class MulliganError extends Error {
  override name = "MulliganError";
}

/**
 * An order failed or went unanswered. Throw the machine away.
 * The guest may be halfway between two states. Nothing here retries.
 */
export class MachineLost extends MulliganError {
  override name = "MachineLost";
}
