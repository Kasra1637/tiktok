import { createContext, useContext } from "react";
import { isClerkConfigured } from "../../lib/clerk";

// A missing hosted identity is not the local-development account.
export const AccountOwner = createContext(isClerkConfigured ? null : "anonymous");
export const useAccountOwner = () => useContext(AccountOwner);
