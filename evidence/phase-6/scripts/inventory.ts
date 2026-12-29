import { connect } from "virtax";
import { inventory } from "./pool.js";

const client = await connect();
try {
  await inventory(client, process.argv[2] ?? "list");
} finally {
  await client.close();
}
process.exit(0);
