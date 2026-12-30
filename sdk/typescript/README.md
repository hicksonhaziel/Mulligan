# mulligan

Mark a running [virtax](https://github.com/boxd-sh/virtax) machine, run jobs on
it and take it back to the marked instant. The TypeScript client of
[Mulligan](https://github.com/hicksonhaziel/Mulligan).

[Guide](https://github.com/hicksonhaziel/Mulligan/blob/main/docs/typescript.md) ·
[Example](https://github.com/hicksonhaziel/Mulligan/blob/main/examples/typescript/rewind.mts)

```ts
import { Machine } from "mulligan";

const machine = new Machine("mch_...");

await machine.marked(async (mark) => {
  // break the guest
  await mark.rewind(); // memory, processors, devices and disk are back
});
```

It runs on the server that holds the machine, as root. It needs Linux and Node
22.18 or later and has no dependencies. It is not on npm.

A failed or missing answer is a `MachineLost`. Throw that machine away.

## License

Apache-2.0
