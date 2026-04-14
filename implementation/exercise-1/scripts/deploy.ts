import { ethers } from "hardhat";
import fs from "fs";
import path from "path";

async function main() {
  const [deployer] = await ethers.getSigners();
  console.log("Deploying VendingMachine with account:", deployer.address);

  const VendingMachine = await ethers.getContractFactory("VendingMachine");
  const vm = await VendingMachine.deploy();
  await vm.waitForDeployment();

  const address = await vm.getAddress();
  console.log("VendingMachine deployed to:", address);

  // Write the address to a file so the Python app can pick it up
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
