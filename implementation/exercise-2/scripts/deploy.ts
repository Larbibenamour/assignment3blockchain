import { ethers } from "hardhat";
import fs from "fs";
import path from "path";

async function main() {
  const [deployer] = await ethers.getSigners();
  console.log("Deploying TicketMarket with account:", deployer.address);

  const TicketMarket = await ethers.getContractFactory("TicketMarket");
  const tm = await TicketMarket.deploy();
  await tm.waitForDeployment();

  const address = await tm.getAddress();
  console.log("TicketMarket deployed to:", address);

  // Seed at least two events (assignment requirement)
  const seed = [
    {
      name: "Rock Night",
      date: "2025-06-15",
      priceEth: "0.05",
      total: 50,
    },
    {
      name: "Jazz Evening",
      date: "2025-07-20",
      priceEth: "0.03",
      total: 30,
    },
  ] as const;

  for (const ev of seed) {
    const tx = await tm.createEvent(
      ev.name,
      ev.date,
      ethers.parseEther(ev.priceEth),
      ev.total
    );
    await tx.wait();
  }
  console.log("Seeded default events:", seed.map((e) => e.name).join(", "));

  const deployInfo = {
    address,
    network: "ganache",
    deployer: deployer.address,
  };

  const outPath = path.join(__dirname, "../app/deployed.json");
  fs.writeFileSync(outPath, JSON.stringify(deployInfo, null, 2));
  console.log("Deployment info saved to app/deployed.json");
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
