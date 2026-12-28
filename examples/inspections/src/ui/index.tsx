// The look of this app's controls. nsh/base has their behavior, focus and accessibility.
import { platform, Text, View } from "nsh";
import { Button, Input, Radio, RadioGroup } from "nsh/base";

const FOCUS = "border-2 border-transparent focus:border-ring";

export function Heading(props: { children: string }) {
  return (
    <Text role="header" accessibilityLevel={1} class="text-2xl font-semibold text-foreground">
      {props.children}
    </Text>
  );
}

export function Action(props: { label: string; onPress: () => void }) {
  return (
    <Button
      onPress={props.onPress}
      class={`min-h-12 items-center justify-center rounded-(--radius) bg-secondary px-4 active:opacity-70 ${FOCUS}`}
    >
      <Text class="text-base font-medium text-secondary-foreground">{props.label}</Text>
    </Button>
  );
}

/** One choice out of a few. */
export function Choices(props: {
  label: string;
  options: { value: string; label: string }[];
  value: string | null;
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <View class="gap-2">
      <Text class="text-sm font-medium text-foreground">{props.label}</Text>
      <RadioGroup accessibilityLabel={props.label} class="gap-1">
        <Each of={props.options}>
          {(option) => (
            <Radio
              checked={props.value === option().value}
              disabled={props.disabled}
              onChange={() => props.onChange(option().value)}
              class={`group min-h-12 flex-row items-center gap-3 rounded-(--radius) px-2 disabled:opacity-50 ${FOCUS}`}
            >
              <View class="size-5 items-center justify-center rounded-full border-2 border-muted-foreground group-checked:border-primary">
                <View class="size-2.5 rounded-full group-checked:bg-primary" />
              </View>
              <Text class="text-base text-foreground">{option().label}</Text>
            </Radio>
          )}
        </Each>
      </RadioGroup>
    </View>
  );
}

/** A text of several lines, with its label above. */
export function Field(props: {
  label: string;
  value: string;
  maxLength: number;
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <View class="gap-2">
      <Text class="text-sm font-medium text-foreground">{props.label}</Text>
      <Input
        accessibilityLabel={props.label}
        // On Android, NSH 0.11.1 puts the label on a view around the field, and TalkBack finds a
        // field without a name. A placeholder is the field's own.
        placeholder={platform.os === "android" ? props.label : undefined}
        value={props.value}
        maxLength={props.maxLength}
        multiline
        disabled={props.disabled}
        // On Android, NSH 0.11.1 still takes text into a disabled field, and keeps showing it when the value changes.
        readonly={props.disabled}
        onChange={({ value }) => props.onChange(value)}
        class="min-h-24 rounded-(--radius) border-2 border-input bg-background p-3 text-base text-foreground disabled:opacity-50 focus:border-ring"
      />
    </View>
  );
}

/** What happened to the person's work. Screen readers hear when it changes. */
export function Status(props: { children: string }) {
  // The role is on a view around the text. On the text itself, GTK tells a screen reader that
  // there's a status, but not what it says.
  return (
    <View role="status" accessibilityLiveRegion="polite">
      <Text class="text-base text-foreground">{props.children}</Text>
    </View>
  );
}
