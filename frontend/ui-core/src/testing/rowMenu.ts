/**
 * Reaching an Annotations row's menu from a test: its ⋯ holds the object's class
 * (Class ▸), its track and its delete, so a test that deletes or reassigns from
 * the panel opens it the way a person does.
 */

import { screen } from "@testing-library/react";
/** The two presses these need — met by `userEvent` and by a `userEvent.setup()` instance alike. */
interface User {
  click(element: Element): Promise<unknown>;
  keyboard(text: string): Promise<unknown>;
}

/** Open row `index`'s ⋯ menu. */
export async function openRowMenu(user: User, index: number): Promise<void> {
  await user.click(await screen.findByTestId(`object-menu-${index}`));
}

/** Delete row `index`'s object from its menu — the same command the keyboard's Delete runs. */
export async function deleteRow(user: User, index: number): Promise<void> {
  await openRowMenu(user, index);
  await user.click(await screen.findByTestId(`object-delete-${index}`));
}

/** Open row `index`'s menu and its Class submenu from the keyboard, so a digit reaches it. */
export async function openClassMenu(user: User, index: number): Promise<void> {
  await openRowMenu(user, index);
  (await screen.findByTestId(`object-reclass-${index}`)).focus();
  await user.keyboard("{ArrowRight}");
}
